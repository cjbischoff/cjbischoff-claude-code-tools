#!/usr/bin/env python3
"""Evaluator statistics for the validate-evaluator skill.

Subcommands: ``split``, ``check``, ``metrics``, ``correct``, ``ci``. The positive class is
Pass. Python 3.11+ standard library only, no network.

Exit codes: 0 ok. 1 data error. 2 usage. 3 statistics undefined. 4 test set already opened
with a different evaluator hash. 5 split locked because the test set is open.

Example:
    python3 evalstats.py split --labels evals/labels/fm.jsonl --out evals/labels/fm.split.json
"""

import argparse
import datetime
import hashlib
import json
import math
import os
import random
import sys
import tempfile
from pathlib import Path

# --- constants shared with references/course-constants.md (names and values must match) ---
LABELS_MIN_PER_CLASS = 30  # fewest non-Defer labels per class unless --allow-small
SPLIT_TRAIN = 0.15  # share of each class that goes to train
SPLIT_DEV = 0.45  # share of each class that goes to dev
SPLIT_TEST = 0.40  # share of each class that goes to test
BOOTSTRAP_N = 2000  # default number of bootstrap resamples for `ci`
WILSON_Z = 1.96  # z value for a 95 percent Wilson interval
BOOTSTRAP_MIN_DENOM = 0.000001  # 1e-6; a resample with TPR + TNR - 1 at or below this is dropped
BOOTSTRAP_MAX_DROPPED = 0.5  # exit 3 when more than this share of resamples is dropped
MIN_BORDERLINE_FOR_TRAIN = 3  # borderline labels needed to guarantee one in train
CI_LOWER_PERCENT = 2.5  # lower bootstrap percentile (nearest-rank)
CI_UPPER_PERCENT = 97.5  # upper bootstrap percentile (nearest-rank)
MAX_LINE_BYTES = 1048576  # JSONL line cap in bytes, checked before parsing

# --- local constants (not shared) ---
DEFAULT_SPLIT_SEED = 42  # default `split --seed`
DEFAULT_CI_SEED = 0  # default `ci --seed`
ROUND_EPS = 1e-9  # guards round-half-up against float error such as 7.4999999999
EXIT_OK, EXIT_DATA, EXIT_USAGE, EXIT_UNDEFINED, EXIT_HASH, EXIT_LOCKED = 0, 1, 2, 3, 4, 5
CLASSES = ("Pass", "Fail")  # the two classes that count
ALL_LABELS = ("Pass", "Fail", "Defer")  # every label value a label file may hold
SETS = ("train", "dev", "test")
LLM_SOURCES = frozenset({"suggestion", "breadth"})  # LLM-proposed ids never enter test
SHOWN_IDS = 5  # ids quoted in one-line error messages


class StatsError(Exception):
    """An error that ends the run with one stderr line and an exit code."""

    def __init__(self, message, code=EXIT_DATA):
        """Stores the message and the exit code.

        Args:
            message: One-line description printed to stderr.
            code: Process exit code.
        """
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ file io


def read_jsonl(path):
    """Reads a JSONL file of objects, rejecting any line over MAX_LINE_BYTES before parsing.

    Args:
        path: File path.

    Returns:
        A list of dicts, one per non-blank line.

    Raises:
        StatsError: If the file is unreadable, a line is too long, or a line is not an object.
    """
    rows = []
    try:
        f = open(path, "rb")
    except OSError as e:
        raise StatsError(f"cannot read {path}: {e.strerror}") from e
    with f:
        n = 0
        while raw := f.readline(MAX_LINE_BYTES + 1):
            n += 1
            if len(raw) > MAX_LINE_BYTES:
                raise StatsError(f"{path} line {n} too long (over {MAX_LINE_BYTES} bytes)")
            if not raw.strip():
                continue
            try:
                obj = json.loads(raw)
            except ValueError as e:
                raise StatsError(f"{path} line {n} is not valid JSON") from e
            if not isinstance(obj, dict):
                raise StatsError(f"{path} line {n} is not a JSON object")
            rows.append(obj)
    return rows


def read_json(path):
    """Reads one JSON object from a file.

    Args:
        path: File path.

    Returns:
        The parsed dict.

    Raises:
        StatsError: If the file is unreadable or does not hold a JSON object.
    """
    try:
        obj = json.loads(Path(path).read_text())
    except OSError as e:
        raise StatsError(f"cannot read {path}: {e.strerror}") from e
    except ValueError as e:
        raise StatsError(f"{path} is not valid JSON") from e
    if not isinstance(obj, dict):
        raise StatsError(f"{path} is not a JSON object")
    return obj


def write_json(path, obj):
    """Writes JSON atomically (temp file, then os.replace).

    Args:
        path: Target path.
        obj: JSON-serializable value.
    """
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def now_iso():
    """Returns the current UTC time as an ISO-8601 string."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path):
    """Returns the hex sha256 of a file's bytes (the evaluator hash).

    Raises:
        StatsError: If the file is unreadable.
    """
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as e:
        raise StatsError(f"cannot read {path}: {e.strerror}") from e


def state_path(splitfile):
    """Returns the state.json path that belongs to a split file.

    Args:
        splitfile: Path of ``<fm>.split.json``.

    Returns:
        ``<fm>.state.json`` next to it.
    """
    p = Path(splitfile)
    suffix = ".split.json"
    stem = p.name[: -len(suffix)] if p.name.endswith(suffix) else p.stem
    return p.with_name(stem + ".state.json")


def load_state(splitfile):
    """Loads the state file for a split file, or an empty dict when none exists."""
    p = state_path(splitfile)
    return read_json(p) if p.exists() else {}


# ----------------------------------------------------------------- labels


def load_labels(path):
    """Loads a labels file with last-line-wins resolution and drops Defer.

    Args:
        path: ``labels/<fm>.jsonl``.

    Returns:
        Dict trace_id -> {"label", "borderline", "source"} for Pass and Fail labels only.

    Raises:
        StatsError: On a missing trace_id, an unknown label, or mixed failure modes.
    """
    latest = {}
    modes = set()
    for rec in read_jsonl(path):
        tid = rec.get("trace_id")
        if not isinstance(tid, str) or not tid:
            raise StatsError(f"{path}: a line has no trace_id")
        if rec.get("label") not in ALL_LABELS:
            raise StatsError(f"{path}: unknown label {rec.get('label')!r} for {tid}")
        modes.add(rec.get("failure_mode"))
        latest[tid] = {
            "label": rec["label"],
            "borderline": bool(rec.get("borderline", False)),
            "source": rec.get("source", "random"),
        }
    if len(modes) > 1:
        raise StatsError(f"{path} mixes failure modes; use one file per failure mode")
    return {t: r for t, r in latest.items() if r["label"] != "Defer"}


def load_preds(path):
    """Loads a predictions file, one line per trace id.

    Args:
        path: ``preds-<set>.jsonl`` with ``trace_id`` and ``result``.

    Returns:
        Dict trace_id -> "Pass" or "Fail".

    Raises:
        StatsError: On a duplicate id, a missing field, or a result other than Pass or Fail.
    """
    out = {}
    for rec in read_jsonl(path):
        tid = rec.get("trace_id")
        if not isinstance(tid, str) or not tid:
            raise StatsError(f"{path}: a line has no trace_id")
        if rec.get("result") not in CLASSES:
            raise StatsError(f"{path}: unknown result {rec.get('result')!r} for {tid}")
        if tid in out:
            raise StatsError(f"{path}: duplicate id {tid}")
        out[tid] = rec["result"]
    return out


def assigned_sha256(triples):
    """Hashes sorted (id, label, set) rows.

    Args:
        triples: Iterable of (trace_id, label, set_name).

    Returns:
        Hex sha256 string.
    """
    body = "".join(f"{i}\t{label}\t{s}\n" for i, label, s in sorted(triples))
    return hashlib.sha256(body.encode()).hexdigest()


def load_split(path):
    """Loads and validates a split file.

    Args:
        path: ``<fm>.split.json``.

    Returns:
        The parsed dict.

    Raises:
        StatsError: On a malformed file or an id that sits in two sets.
    """
    doc = read_json(path)
    seen = set()
    for s in SETS:
        ids = doc.get(s)
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise StatsError(f"{path}: {s} is not a list of ids")
        if seen & set(ids):
            raise StatsError(f"{path}: an id sits in more than one set")
        seen |= set(ids)
    if not isinstance(doc.get("assigned_sha256"), str):
        raise StatsError(f"{path}: assigned_sha256 is missing")
    return doc


def verify_split(active, split):
    """Checks every assigned id still carries its label.

    Args:
        active: Result of load_labels.
        split: Result of load_split.

    Raises:
        StatsError: If an assigned id has no Pass or Fail label, or the hash differs.
    """
    triples, missing = [], []
    for s in SETS:
        for i in split[s]:
            if i in active:
                triples.append((i, active[i]["label"], s))
            else:
                missing.append(i)
    if missing:
        shown = ", ".join(missing[:SHOWN_IDS])
        raise StatsError(f"assigned ids without a Pass or Fail label ({len(missing)}): {shown}")
    if assigned_sha256(triples) != split["assigned_sha256"]:
        raise StatsError("assigned_sha256 mismatch: an assigned id was relabeled")


# ------------------------------------------------------------------ split


def round_half_up(x):
    """Rounds a non-negative float half up."""
    return int(math.floor(x + 0.5 + ROUND_EPS))


def spread(quota, sizes):
    """Spreads a quota across strata proportionally by largest remainder.

    Args:
        quota: Items to place. Must not exceed sum(sizes).
        sizes: Capacity weight per stratum.

    Returns:
        A list of per-stratum counts that sums to quota.
    """
    total = sum(sizes)
    if total == 0 or quota == 0:
        return [0] * len(sizes)
    base = [quota * s // total for s in sizes]
    rem = [quota * s % total for s in sizes]
    order = sorted(range(len(sizes)), key=lambda i: (-rem[i], i))
    for i in order[: quota - sum(base)]:
        base[i] += 1
    return base


def _eligible(active, tid):
    return active[tid]["source"] not in LLM_SOURCES


def _allocate(active, assign, rng):
    """Assigns every id missing from `assign` to a set, filling per-class quotas.

    Mutates `assign`. Returns the per-class test quota shortfall.
    """
    short = {}
    for cls in CLASSES:
        ids = [i for i in sorted(active) if active[i]["label"] == cls]
        n = len(ids)
        n_test, n_train = round_half_up(SPLIT_TEST * n), round_half_up(SPLIT_TRAIN * n)
        have = {s: sum(1 for i in ids if assign.get(i) == s) for s in SETS}
        strata = []
        for borderline in (False, True):
            group = [i for i in ids if i not in assign and active[i]["borderline"] == borderline]
            rng.shuffle(group)
            strata.append(group)
        elig = [[i for i in g if _eligible(active, i)] for g in strata]
        want_test = min(max(0, n_test - have["test"]), sum(map(len, elig)))
        picked = set()
        for g, k in zip(elig, spread(want_test, [len(g) for g in elig]), strict=True):
            for i in g[:k]:
                assign[i] = "test"
                picked.add(i)
        left = [[i for i in g if i not in picked] for g in strata]
        want_train = min(max(0, n_train - have["train"]), sum(map(len, left)))
        for g, k in zip(left, spread(want_train, [len(g) for g in left]), strict=True):
            for j, i in enumerate(g):
                assign[i] = "train" if j < k else "dev"
        got = sum(1 for i in ids if assign[i] == "test")
        if got == 0:
            raise StatsError(f"no eligible test id in class {cls}")
        short[cls] = max(0, n_test - got)
    return short


def _fix_borderline(active, assign, movable):
    """Swaps ids of one class so train, test, and dev each hold a borderline id if possible."""
    border = [i for i in assign if active[i]["borderline"]]
    if len(border) < MIN_BORDERLINE_FOR_TRAIN:
        return

    def count(s):
        return sum(1 for i in border if assign[i] == s)

    for target in ("train", "test", "dev"):
        if count(target):
            continue
        donors = sorted(
            (b for b in border if b in movable and assign[b] != target and count(assign[b]) >= 2),
            key=lambda b: (-count(assign[b]), b),
        )
        for b in donors:
            src = assign[b]
            if (target == "test" or src == "test") and not _eligible(active, b):
                continue
            partner = next(
                (
                    i
                    for i in sorted(movable)
                    if assign[i] == target
                    and not active[i]["borderline"]
                    and active[i]["label"] == active[b]["label"]
                    and (src != "test" or _eligible(active, i))
                ),
                None,
            )
            if partner is not None:
                assign[b], assign[partner] = target, src
                break


def _warn(msg):
    print(f"evalstats: warning: {msg}", file=sys.stderr)


def warn_short(split_doc, active):
    """Prints a warning for each class whose test set is short, with the actual n."""
    for cls, short in (split_doc.get("test_short") or {}).items():
        if short:
            n = sum(1 for i in split_doc["test"] if active.get(i, {}).get("label") == cls)
            _warn(f"{cls} test set is short: n={n}, {short} below target; the CI will be wide")
    if split_doc.get("allow_small"):
        _warn("split made with --allow-small; rates rest on fewer than the minimum labels")


def cmd_split(args):
    """Creates or extends a split file."""
    out = Path(args.out)
    state = load_state(out)
    if state.get("test_opened") and not args.fresh_test:
        raise StatsError("split locked: test set is open; use --fresh-test", EXIT_LOCKED)
    active = load_labels(args.labels)
    counts = {c: sum(1 for r in active.values() if r["label"] == c) for c in CLASSES}
    for cls, n in counts.items():
        if n == 0:
            raise StatsError(f"missing class {cls}: no {cls} labels")
    existing = load_split(out) if out.exists() else None
    allow = args.allow_small or bool(existing and existing.get("allow_small"))
    for cls, n in counts.items():
        if n < LABELS_MIN_PER_CLASS:
            if not allow:
                raise StatsError(
                    f"class {cls} has {n} labels, below LABELS_MIN_PER_CLASS "
                    f"{LABELS_MIN_PER_CLASS}; add labels or pass --allow-small"
                )
            _warn(f"class {cls} has {n} labels, below the minimum {LABELS_MIN_PER_CLASS}")
    assign, movable = {}, set(active)
    if args.fresh_test:
        if existing is None:
            raise StatsError("--fresh-test needs an existing split file")
        if not state.get("test_opened"):
            raise StatsError("--fresh-test needs an opened test set", EXIT_USAGE)
    if existing is not None:
        verify_split(active, existing)
        for s in SETS:
            for i in existing[s]:
                assign[i] = "dev" if args.fresh_test and s == "test" else s
        movable -= set(assign)
        seed = existing["seed"]
    else:
        seed = args.seed
    short = _allocate(active, assign, random.Random(seed))
    _fix_borderline(active, assign, movable)
    sets = {s: sorted(i for i, v in assign.items() if v == s) for s in SETS}
    border = [i for i in active if active[i]["borderline"]]
    doc = {
        "schema_version": 1,
        "seed": seed,
        "ratios": {"train": SPLIT_TRAIN, "dev": SPLIT_DEV, "test": SPLIT_TEST},
        **sets,
        "no_borderline": len(border) < MIN_BORDERLINE_FOR_TRAIN
        or not any(active[i]["borderline"] for i in sets["train"]),
        "allow_small": allow,
        "assigned_sha256": assigned_sha256((i, active[i]["label"], s) for i, s in assign.items()),
    }
    if any(short.values()):
        doc["test_short"] = short
    write_json(out, doc)
    if args.fresh_test:
        hist = state.get("test_history", []) + [
            {"opened": state["test_opened"], "evaluator_sha256": state.get("evaluator_sha256")}
        ]
        write_json(state_path(out), {"test_history": hist})
    warn_short(doc, active)
    for cls in CLASSES:
        for s in SETS:
            ids = [i for i in sets[s] if active[i]["label"] == cls]
            nb = sum(1 for i in ids if active[i]["borderline"])
            print(f"{cls} {s} n={len(ids)} plain={len(ids) - nb} borderline={nb}")
    return EXIT_OK


def cmd_check(args):
    """Checks that every assigned id still carries its label."""
    active = load_labels(args.labels)
    split = load_split(args.splitfile)
    verify_split(active, split)
    print(f"ok: {sum(len(split[s]) for s in SETS)} assigned ids match")
    return EXIT_OK


# ------------------------------------------------------------- statistics


def wilson(k, n):
    """Wilson score interval for k successes in n trials at WILSON_Z.

    Args:
        k: Successes.
        n: Trials, above zero.

    Returns:
        (lo, hi) tuple.
    """
    p, z2 = k / n, WILSON_Z**2
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = WILSON_Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def rogan_gladen(tpr, tnr, p_obs):
    """Corrects an observed pass rate for judge error, clipped to [0, 1].

    Args:
        tpr: True positive rate (Pass is positive).
        tnr: True negative rate.
        p_obs: Observed pass rate.

    Returns:
        Corrected rate theta.

    Raises:
        StatsError: With exit 3 when tpr + tnr - 1 is at or below 0.
    """
    d = tpr + tnr - 1
    if d <= 0:
        raise StatsError(f"undefined: TPR + TNR - 1 = {d:.4f}, not above 0", EXIT_UNDEFINED)
    return min(1.0, max(0.0, (p_obs + tnr - 1) / d))


def pairs_for(active, split, preds, name):
    """Joins human labels and predictions for one set, requiring exact coverage.

    Args:
        active: Result of load_labels.
        split: Result of load_split.
        preds: Result of load_preds.
        name: Set name (dev or test).

    Returns:
        Dict class -> list of 1 (prediction equals Pass) or 0, by human class.

    Raises:
        StatsError: If a set id has no prediction or a prediction id is not in the set.
    """
    ids = set(split[name])
    missing, extra = sorted(ids - set(preds)), sorted(set(preds) - ids)
    if missing:
        raise StatsError(f"{len(missing)} {name} ids have no prediction: {missing[0]} ...")
    if extra:
        raise StatsError(f"{len(extra)} prediction ids are not in {name}: {extra[0]} ...")
    out = {c: [] for c in CLASSES}
    for i in sorted(ids):
        out[active[i]["label"]].append(1 if preds[i] == "Pass" else 0)
    return out


def check_evaluator_hash(state, digest, need_open):
    """Applies the one-test-run rule against state.json.

    Args:
        state: Loaded state dict.
        digest: sha256 of the evaluator file.
        need_open: True when the test set must already be open (ci).

    Raises:
        StatsError: Exit 4 on a different evaluator hash, exit 1 when need_open and not open.
    """
    if state.get("test_opened"):
        if state.get("evaluator_sha256") != digest:
            raise StatsError("test set already opened with a different evaluator", EXIT_HASH)
    elif need_open:
        raise StatsError("test set not opened: run metrics --split test first")


def cmd_metrics(args):
    """Prints TPR, TNR, confusion counts, and Wilson intervals for dev or test."""
    active = load_labels(args.labels)
    split = load_split(args.splitfile)
    verify_split(active, split)
    digest = sha256_file(args.evaluator)
    state = load_state(args.splitfile)
    if args.split == "test":
        check_evaluator_hash(state, digest, need_open=False)
    by_class = pairs_for(active, split, load_preds(args.preds), args.split)
    # Each list holds 1 when the evaluator said Pass, grouped by the human class.
    tp, fp = sum(by_class["Pass"]), sum(by_class["Fail"])
    fn, tn = len(by_class["Pass"]) - tp, len(by_class["Fail"]) - fp
    if tp + fn == 0 or tn + fp == 0:
        raise StatsError(f"{args.split} set has no {'Pass' if tp + fn == 0 else 'Fail'} ids")
    tpr, tnr = tp / (tp + fn), tn / (tn + fp)
    res = {
        "split": args.split,
        "n": tp + fn + tn + fp,
        "tpr": tpr,
        "tnr": tnr,
        "tp": tp,
        "fn": fn,
        "tn": tn,
        "fp": fp,
        "tpr_ci": list(wilson(tp, tp + fn)),
        "tnr_ci": list(wilson(tn, tn + fp)),
        "evaluator_sha256": digest,
    }
    if args.split == "test":
        warn_short(split, active)
        if not state.get("test_opened"):
            write_json(
                state_path(args.splitfile),
                {**state, "test_opened": now_iso(), "evaluator_sha256": digest},
            )
    if args.json:
        print(json.dumps(res))
    else:
        for name, k, n, ci in (
            ("TPR", tp, tp + fn, res["tpr_ci"]),
            ("TNR", tn, tn + fp, res["tnr_ci"]),
        ):
            print(f"{name}: {k / n:.4f} ({k}/{n}) Wilson 95% [{ci[0]:.4f}, {ci[1]:.4f}]")
        print(f"split={args.split} n={res['n']} TP={tp} FN={fn} TN={tn} FP={fp}")
    return EXIT_OK


def cmd_correct(args):
    """Prints the corrected pass rate."""
    print(f"theta={rogan_gladen(args.tpr, args.tnr, args.p_obs):.4f}")
    return EXIT_OK


def percentile(sorted_vals, pct):
    """Nearest-rank percentile of a sorted list.

    Args:
        sorted_vals: Non-empty ascending list.
        pct: Percentile in (0, 100].

    Returns:
        The value at rank ceil(pct / 100 * N).
    """
    rank = max(1, math.ceil(pct / 100 * len(sorted_vals)))
    return sorted_vals[rank - 1]


def bootstrap(pass_hits, fail_hits, prod, n_boot, seed):
    """Bootstraps theta, resampling test pairs per class and production predictions.

    Each resample draws within each human class (sizes fixed) and redraws the production
    predictions, so p_obs varies per resample.

    Args:
        pass_hits: 1 when the evaluator said Pass, for human Pass ids.
        fail_hits: 1 when the evaluator said Pass, for human Fail ids.
        prod: 1 when the evaluator said Pass, for production ids.
        n_boot: Number of resamples.
        seed: Seed for random.Random.

    Returns:
        (sorted thetas kept, number dropped).
    """
    rng = random.Random(seed)
    n_p, n_f, m = len(pass_hits), len(fail_hits), len(prod)
    thetas, dropped = [], 0
    for _ in range(n_boot):
        tpr = sum(rng.choices(pass_hits, k=n_p)) / n_p
        tnr = 1 - sum(rng.choices(fail_hits, k=n_f)) / n_f
        p_obs = sum(rng.choices(prod, k=m)) / m
        d = tpr + tnr - 1
        if d <= BOOTSTRAP_MIN_DENOM:
            dropped += 1
            continue
        thetas.append(min(1.0, max(0.0, (p_obs + tnr - 1) / d)))
    return sorted(thetas), dropped


def cmd_ci(args):
    """Prints the corrected production pass rate with a bootstrap interval as JSON."""
    active = load_labels(args.labels)
    split = load_split(args.splitfile)
    verify_split(active, split)
    check_evaluator_hash(load_state(args.splitfile), sha256_file(args.evaluator), need_open=True)
    by_class = pairs_for(active, split, load_preds(args.test_preds), "test")
    prod_preds = load_preds(args.prod_preds)
    if not prod_preds:
        raise StatsError("no production predictions")
    pass_hits = by_class["Pass"]
    fail_hits = by_class["Fail"]
    if not pass_hits or not fail_hits:
        raise StatsError("test set has no Pass or no Fail ids")
    prod = [1 if r == "Pass" else 0 for r in prod_preds.values()]
    tpr = sum(pass_hits) / len(pass_hits)
    tnr = 1 - sum(fail_hits) / len(fail_hits)
    p_obs = sum(prod) / len(prod)
    theta = rogan_gladen(tpr, tnr, p_obs)
    thetas, dropped = bootstrap(pass_hits, fail_hits, prod, args.n_boot, args.seed)
    if not thetas or dropped > args.n_boot * BOOTSTRAP_MAX_DROPPED:
        raise StatsError(
            f"undefined: {dropped} of {args.n_boot} resamples dropped (TPR + TNR - 1 too small)",
            EXIT_UNDEFINED,
        )
    print(
        json.dumps(
            {
                "theta": theta,
                "lo": percentile(thetas, CI_LOWER_PERCENT),
                "hi": percentile(thetas, CI_UPPER_PERCENT),
                "p_obs": p_obs,
                "n_prod": len(prod),
                "n_boot": args.n_boot,
                "n_dropped": dropped,
                "seed": args.seed,
            }
        )
    )
    return EXIT_OK


# -------------------------------------------------------------------- cli


def _unit_float(text):
    x = float(text)
    if not 0.0 <= x <= 1.0:
        raise argparse.ArgumentTypeError(f"{text} is not in 0..1")
    return x


def _positive_int(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError(f"{text} is not a positive integer")
    return n


def build_parser():
    """Builds the argparse parser for all subcommands."""
    p = argparse.ArgumentParser(prog="evalstats.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("split", help="create or extend a train/dev/test split")
    s.add_argument("--labels", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--seed", type=int, default=DEFAULT_SPLIT_SEED)
    s.add_argument("--allow-small", action="store_true")
    s.add_argument("--fresh-test", action="store_true")
    s.set_defaults(fn=cmd_split)

    c = sub.add_parser("check", help="verify assigned ids still carry their labels")
    c.add_argument("--labels", required=True)
    c.add_argument("--splitfile", required=True)
    c.set_defaults(fn=cmd_check)

    m = sub.add_parser("metrics", help="TPR, TNR, and Wilson intervals on dev or test")
    m.add_argument("--split", choices=("dev", "test"), required=True)
    m.add_argument("--splitfile", required=True)
    m.add_argument("--labels", required=True)
    m.add_argument("--preds", required=True)
    m.add_argument("--evaluator", required=True)
    m.add_argument("--json", action="store_true")
    m.set_defaults(fn=cmd_metrics)

    r = sub.add_parser("correct", help="Rogan-Gladen corrected rate")
    r.add_argument("--tpr", type=_unit_float, required=True)
    r.add_argument("--tnr", type=_unit_float, required=True)
    r.add_argument("--p-obs", type=_unit_float, required=True)
    r.set_defaults(fn=cmd_correct)

    ci = sub.add_parser("ci", help="corrected production rate with a bootstrap interval")
    ci.add_argument("--labels", required=True)
    ci.add_argument("--splitfile", required=True)
    ci.add_argument("--test-preds", required=True)
    ci.add_argument("--prod-preds", required=True)
    ci.add_argument("--evaluator", required=True)
    ci.add_argument("--n-boot", type=_positive_int, default=BOOTSTRAP_N)
    ci.add_argument("--seed", type=int, default=DEFAULT_CI_SEED)
    ci.set_defaults(fn=cmd_ci)
    return p


def main(argv=None):
    """Runs the CLI.

    Args:
        argv: Argument list, or None for sys.argv.

    Returns:
        The process exit code.
    """
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except StatsError as e:
        print(f"evalstats: error: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
