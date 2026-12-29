"""Tests for skills/validate-evaluator/scripts/evalstats.py (spec sections 6.1 and 9)."""

import hashlib
import importlib.util
import json
import math
import random
import subprocess
import sys
import time
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPT = PLUGIN / "skills/validate-evaluator/scripts/evalstats.py"
FIXTURE_LABELS = PLUGIN / "tests/fixtures/stats_labels_100.jsonl"

_spec = importlib.util.spec_from_file_location("evalstats", SCRIPT)
ES = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ES)

# Time bound for the hostile-input test (spec section 9, chosen bound).
HOSTILE_LIMIT_S = 10


def run(*args):
    """Runs evalstats.py as a subprocess and returns the CompletedProcess."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True
    )


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def label_rows(n_pass, n_fail, *, source="random", borderline=(), sources=None, start=0):
    """Builds label records: ids p0000.. (Pass) and f0000.. (Fail)."""
    rows = []
    for cls, n, prefix in (("Pass", n_pass, "p"), ("Fail", n_fail, "f")):
        for i in range(start, start + n):
            tid = f"{prefix}{i:04d}"
            rows.append(
                {
                    "trace_id": tid,
                    "failure_mode": "fm",
                    "label": cls,
                    "borderline": tid in borderline,
                    "source": (sources or {}).get(tid, source),
                    "note": "",
                    "labeler": "t",
                    "ts": "2026-01-01T00:00:00Z",
                }
            )
    return rows


def label_of(rows):
    return {r["trace_id"]: r["label"] for r in rows}


def make_split(path, rows, sets):
    """Writes a hand-built split file. `sets` maps train/dev/test to id lists."""
    lab = label_of(rows)
    triples = [(i, lab[i], s) for s, ids in sets.items() for i in ids]
    doc = {
        "schema_version": 1,
        "seed": 0,
        "ratios": {"train": 0.15, "dev": 0.45, "test": 0.40},
        "train": sets.get("train", []),
        "dev": sets.get("dev", []),
        "test": sets.get("test", []),
        "no_borderline": True,
        "allow_small": True,
        "assigned_sha256": ES.assigned_sha256(triples),
    }
    path.write_text(json.dumps(doc))


def preds(path, ids, lab, wrong=()):
    """Writes predictions equal to the human label, flipped for ids in `wrong`."""
    flip = {"Pass": "Fail", "Fail": "Pass"}
    write_jsonl(
        path,
        [{"trace_id": i, "result": flip[lab[i]] if i in wrong else lab[i]} for i in ids],
    )


def read(path):
    return json.loads(Path(path).read_text())


def setup_split(tmp_path, n_pass=50, n_fail=50, **kw):
    rows = label_rows(n_pass, n_fail, **kw)
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    split = tmp_path / "fm.split.json"
    r = run("split", "--labels", labels, "--out", split)
    assert r.returncode == 0, r.stderr
    return rows, labels, split


def per_class(split_doc, rows):
    lab = label_of(rows)
    out = {}
    for s in ("train", "dev", "test"):
        for c in ("Pass", "Fail"):
            out[(s, c)] = sum(1 for i in split_doc[s] if lab[i] == c)
    return out


# ---------------------------------------------------------------- correct


def test_rogan_gladen_example():
    r = run("correct", "--tpr", 0.92, "--tnr", 0.88, "--p-obs", 0.80)
    assert r.returncode == 0
    assert "0.8500" in r.stdout


def test_correct_clips_to_zero_and_one():
    hi = run("correct", "--tpr", 0.9, "--tnr", 0.9, "--p-obs", 1.0)
    lo = run("correct", "--tpr", 0.9, "--tnr", 0.9, "--p-obs", 0.0)
    assert "1.0000" in hi.stdout
    assert "0.0000" in lo.stdout


@pytest.mark.parametrize("tpr,tnr", [(0.5, 0.5), (0.3, 0.5)])
def test_correct_undefined_exit_3(tpr, tnr):
    r = run("correct", "--tpr", tpr, "--tnr", tnr, "--p-obs", 0.5)
    assert r.returncode == 3
    assert r.stderr.count("\n") == 1


# ------------------------------------------------------------------ split


def test_split_200_balanced_is_15_45_40(tmp_path):
    rows, _, split = setup_split(tmp_path, 100, 100)
    doc = read(split)
    assert (len(doc["train"]), len(doc["dev"]), len(doc["test"])) == (30, 90, 80)
    pc = per_class(doc, rows)
    for c in ("Pass", "Fail"):
        assert (pc[("train", c)], pc[("dev", c)], pc[("test", c)]) == (15, 45, 40)


def test_split_50_per_class_is_8_22_20(tmp_path):
    rows, _, split = setup_split(tmp_path)
    pc = per_class(read(split), rows)
    for c in ("Pass", "Fail"):
        assert (pc[("train", c)], pc[("dev", c)], pc[("test", c)]) == (8, 22, 20)


def test_split_prints_counts_per_set_and_stratum(tmp_path):
    rows = label_rows(50, 50, borderline={"p0001", "p0002", "p0003"})
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    r = run("split", "--labels", labels, "--out", tmp_path / "s.json")
    assert "Pass" in r.stdout and "train" in r.stdout and "borderline" in r.stdout


def test_same_seed_same_ids_other_seed_differs(tmp_path):
    rows = label_rows(50, 50)
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    docs = []
    for name, seed in (("a", 7), ("b", 7), ("c", 8)):
        out = tmp_path / f"{name}.split.json"
        assert run("split", "--labels", labels, "--out", out, "--seed", seed).returncode == 0
        docs.append(read(out))
    assert docs[0]["test"] == docs[1]["test"] and docs[0]["train"] == docs[1]["train"]
    assert docs[0]["test"] != docs[2]["test"]


def test_split_json_has_schema_fields(tmp_path):
    _, _, split = setup_split(tmp_path)
    doc = read(split)
    assert doc["schema_version"] == 1
    assert doc["ratios"] == {"train": 0.15, "dev": 0.45, "test": 0.40}
    assert doc["allow_small"] is False and "assigned_sha256" in doc


def test_check_ok_then_relabel_exit_1(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    assert run("check", "--labels", labels, "--splitfile", split).returncode == 0
    rows[0]["label"] = "Fail" if rows[0]["label"] == "Pass" else "Pass"
    write_jsonl(labels, rows)
    r = run("check", "--labels", labels, "--splitfile", split)
    assert r.returncode == 1


def test_assigned_sha256_changes_with_label():
    a = ES.assigned_sha256([("x", "Pass", "dev"), ("y", "Fail", "test")])
    b = ES.assigned_sha256([("x", "Fail", "dev"), ("y", "Fail", "test")])
    assert a != b
    assert a == ES.assigned_sha256([("y", "Fail", "test"), ("x", "Pass", "dev")])


def test_check_reports_missing_assigned_id(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    rows[0]["label"] = "Defer"
    write_jsonl(labels, rows)
    r = run("check", "--labels", labels, "--splitfile", split)
    assert r.returncode == 1 and rows[0]["trace_id"] in r.stderr


def test_stable_split_when_labels_added(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    before = read(split)
    more = label_rows(10, 10, start=50)
    write_jsonl(labels, rows + more)
    r = run("split", "--labels", labels, "--out", split)
    assert r.returncode == 0, r.stderr
    after = read(split)
    for s in ("train", "dev", "test"):
        assert set(before[s]) <= set(after[s])
    assert len(after["train"]) + len(after["dev"]) + len(after["test"]) == 120
    assert run("check", "--labels", labels, "--splitfile", split).returncode == 0


def test_extension_fills_remaining_quota(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    write_jsonl(labels, rows + label_rows(50, 50, start=50))
    assert run("split", "--labels", labels, "--out", split).returncode == 0
    pc = per_class(read(split), rows + label_rows(50, 50, start=50))
    for c in ("Pass", "Fail"):
        assert (pc[("train", c)], pc[("dev", c)], pc[("test", c)]) == (15, 45, 40)


def test_extension_exits_1_on_relabeled_assigned_id(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    rows[0]["label"] = "Fail" if rows[0]["label"] == "Pass" else "Pass"
    write_jsonl(labels, rows + label_rows(1, 1, start=60))
    assert run("split", "--labels", labels, "--out", split).returncode == 1


def test_suggestion_and_breadth_never_in_test(tmp_path):
    sources = {f"p{i:04d}": "suggestion" for i in range(0, 15)}
    sources |= {f"f{i:04d}": "breadth" for i in range(0, 15)}
    rows, _, split = setup_split(tmp_path, sources=sources)
    doc = read(split)
    assert not set(doc["test"]) & set(sources)
    assert len(doc["test"]) == 40


def test_short_fail_quota_proceeds_and_warns(tmp_path):
    sources = {f"f{i:04d}": "suggestion" for i in range(10, 50)}
    rows, labels, split = setup_split(tmp_path, sources=sources)
    doc = read(split)
    pc = per_class(doc, rows)
    assert pc[("test", "Fail")] == 10 and pc[("test", "Pass")] == 20
    assert doc["test_short"] == {"Pass": 0, "Fail": 10}
    r = run("split", "--labels", labels, "--out", tmp_path / "again.split.json")
    assert "n=10" in r.stderr
    ids = doc["test"]
    ev = tmp_path / "judge.md"
    ev.write_text("judge")
    p = tmp_path / "preds-test.jsonl"
    preds(p, ids, label_of(rows))
    m = run(
        "metrics",
        "--split",
        "test",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    assert m.returncode == 0 and "n=10" in m.stderr


def test_zero_eligible_in_class_exit_1(tmp_path):
    sources = {f"f{i:04d}": "suggestion" for i in range(50)}
    rows = label_rows(50, 50, sources=sources)
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    r = run("split", "--labels", labels, "--out", tmp_path / "s.split.json")
    assert r.returncode == 1


@pytest.mark.parametrize("seed", range(6))
def test_three_borderline_labels_put_one_in_train(tmp_path, seed):
    rows = label_rows(50, 50, borderline={"p0001", "p0002", "p0003"})
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    out = tmp_path / "s.split.json"
    assert run("split", "--labels", labels, "--out", out, "--seed", seed).returncode == 0
    doc = read(out)
    assert doc["no_borderline"] is False
    assert {"p0001", "p0002", "p0003"} & set(doc["train"])


def test_fewer_than_three_borderline_sets_flag(tmp_path):
    _, _, split = setup_split(tmp_path, borderline={"p0001", "f0001"})
    assert read(split)["no_borderline"] is True


def test_last_line_wins_and_defer_excluded(tmp_path):
    rows = label_rows(50, 50)
    extra = [
        {**rows[0], "label": "Defer"},  # p0000 deferred later: excluded
        {**rows[50], "label": "Pass"},  # f0000 relabeled Pass: counts as Pass
    ]
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows + extra)
    out = tmp_path / "s.split.json"
    assert run("split", "--labels", labels, "--out", out).returncode == 0
    doc = read(out)
    assigned = doc["train"] + doc["dev"] + doc["test"]
    assert "p0000" not in assigned and "f0000" in assigned
    assert len(assigned) == 99


# ------------------------------------------------------------ data errors


def test_below_min_per_class_exit_1_and_allow_small(tmp_path):
    rows = label_rows(20, 20)
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    out = tmp_path / "s.split.json"
    r = run("split", "--labels", labels, "--out", out)
    assert r.returncode == 1 and str(ES.LABELS_MIN_PER_CLASS) in r.stderr
    r = run("split", "--labels", labels, "--out", out, "--allow-small")
    assert r.returncode == 0 and "warning" in r.stderr.lower()
    assert read(out)["allow_small"] is True


def test_unknown_label_and_missing_class_exit_1(tmp_path):
    rows = label_rows(50, 50)
    rows[3]["label"] = "Maybe"
    labels = tmp_path / "a.jsonl"
    write_jsonl(labels, rows)
    assert run("split", "--labels", labels, "--out", tmp_path / "a.s.json").returncode == 1
    only_pass = tmp_path / "b.jsonl"
    write_jsonl(only_pass, label_rows(60, 0))
    r = run("split", "--labels", only_pass, "--out", tmp_path / "b.s.json")
    assert r.returncode == 1


def test_bad_json_and_missing_file_exit_1(tmp_path):
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json\n")
    assert run("split", "--labels", bad, "--out", tmp_path / "s.json").returncode == 1
    r = run("split", "--labels", tmp_path / "nope.jsonl", "--out", tmp_path / "s.json")
    assert r.returncode == 1


def test_huge_line_rejected_before_parse(tmp_path):
    bad = tmp_path / "huge.jsonl"
    bad.write_text('{"trace_id": "' + "x" * (ES.MAX_LINE_BYTES + 10) + '"}\n')
    r = run("split", "--labels", bad, "--out", tmp_path / "s.json")
    assert r.returncode == 1 and "too long" in r.stderr


def test_usage_errors_exit_2(tmp_path):
    assert run("split", "--out", tmp_path / "s.json").returncode == 2
    assert run().returncode == 2
    assert run("metrics", "--split", "train").returncode == 2


def test_metrics_data_errors_exit_1(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    lab = label_of(rows)
    doc = read(split)
    ev = tmp_path / "e.md"
    ev.write_text("e")

    def go(plist):
        p = tmp_path / "p.jsonl"
        write_jsonl(p, plist)
        return run(
            "metrics",
            "--split",
            "dev",
            "--splitfile",
            split,
            "--labels",
            labels,
            "--preds",
            p,
            "--evaluator",
            ev,
        )

    good = [{"trace_id": i, "result": lab[i]} for i in doc["dev"]]
    assert go(good).returncode == 0
    assert go(good + [good[0]]).returncode == 1  # duplicate id
    assert go(good[1:]).returncode == 1  # missing id
    assert go(good + [{"trace_id": "zzz", "result": "Pass"}]).returncode == 1  # not in labels
    assert go(good + [{"trace_id": doc["test"][0], "result": "Pass"}]).returncode == 1
    bad = [dict(good[0], result="Maybe")] + good[1:]
    assert go(bad).returncode == 1  # unknown label


# ---------------------------------------------------------------- metrics


def test_metrics_2x2_and_wilson(tmp_path):
    rows = label_rows(20, 20)
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    ids = [r["trace_id"] for r in rows]
    split = tmp_path / "s.split.json"
    make_split(split, rows, {"dev": ids})
    wrong = {"p0000", "p0001", "f0000", "f0001", "f0002", "f0003"}  # FN 2, FP 4
    p = tmp_path / "p.jsonl"
    preds(p, ids, label_of(rows), wrong)
    ev = tmp_path / "e.md"
    ev.write_text("e")
    r = run(
        "metrics",
        "--split",
        "dev",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
        "--json",
    )
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert (out["tp"], out["fn"], out["tn"], out["fp"]) == (18, 2, 16, 4)
    assert out["tpr"] == pytest.approx(0.90) and out["tnr"] == pytest.approx(0.80)
    # Hand-computed Wilson 95% interval for 18 of 20: (0.6990, 0.9721).
    assert out["tpr_ci"] == pytest.approx([0.69896, 0.97213], abs=1e-4)
    text = run(
        "metrics",
        "--split",
        "dev",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    assert "TPR" in text.stdout and "TNR" in text.stdout
    assert not (tmp_path / "s.state.json").exists()  # dev never writes state


def test_metrics_empty_denominator_exit_1(tmp_path):
    rows = label_rows(40, 40)
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    ids = [r["trace_id"] for r in rows if r["label"] == "Pass"]
    split = tmp_path / "s.split.json"
    make_split(split, rows, {"dev": ids})
    p = tmp_path / "p.jsonl"
    preds(p, ids, label_of(rows))
    ev = tmp_path / "e.md"
    ev.write_text("e")
    r = run(
        "metrics",
        "--split",
        "dev",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    assert r.returncode == 1


def test_metrics_test_writes_state_with_hash(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    ev = tmp_path / "judge.md"
    ev.write_text("judge v1")
    p = tmp_path / "pt.jsonl"
    preds(p, read(split)["test"], label_of(rows))
    r = run(
        "metrics",
        "--split",
        "test",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    assert r.returncode == 0, r.stderr
    state = read(tmp_path / "fm.state.json")
    assert state["evaluator_sha256"] == hashlib.sha256(b"judge v1").hexdigest()
    assert state["test_opened"]
    # Same evaluator again is allowed and keeps the first open time.
    again = run(
        "metrics",
        "--split",
        "test",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    assert again.returncode == 0
    assert read(tmp_path / "fm.state.json")["test_opened"] == state["test_opened"]


def test_second_test_run_with_other_evaluator_exit_4(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    p = tmp_path / "pt.jsonl"
    preds(p, read(split)["test"], label_of(rows))
    ev1, ev2 = tmp_path / "e1.md", tmp_path / "e2.md"
    ev1.write_text("one")
    ev2.write_text("two")
    base = ["metrics", "--split", "test", "--splitfile", split, "--labels", labels, "--preds", p]
    assert run(*base, "--evaluator", ev1).returncode == 0
    r = run(*base, "--evaluator", ev2)
    assert r.returncode == 4


def test_split_locked_after_test_opened_exit_5(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    p = tmp_path / "pt.jsonl"
    preds(p, read(split)["test"], label_of(rows))
    ev = tmp_path / "e.md"
    ev.write_text("e")
    run(
        "metrics",
        "--split",
        "test",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    assert run("split", "--labels", labels, "--out", split).returncode == 5


def test_fresh_test_moves_old_test_to_dev_and_unlocks(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    old = read(split)
    p = tmp_path / "pt.jsonl"
    preds(p, old["test"], label_of(rows))
    ev = tmp_path / "e.md"
    ev.write_text("e")
    run(
        "metrics",
        "--split",
        "test",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    new_rows = label_rows(50, 50, start=50)
    write_jsonl(labels, rows + new_rows)
    r = run("split", "--labels", labels, "--out", split, "--fresh-test")
    assert r.returncode == 0, r.stderr
    doc = read(split)
    new_ids = {x["trace_id"] for x in new_rows}
    assert set(doc["test"]) <= new_ids
    assert set(old["test"]) <= set(doc["dev"])
    assert set(old["train"]) <= set(doc["train"])
    state = read(tmp_path / "fm.state.json")
    assert "test_opened" not in state and "evaluator_sha256" not in state
    assert len(state["test_history"]) == 1
    assert state["test_history"][0]["evaluator_sha256"] == hashlib.sha256(b"e").hexdigest()
    assert run("split", "--labels", labels, "--out", split).returncode == 0  # unlocked


def test_fresh_test_with_no_new_ids_exit_1(tmp_path):
    rows, labels, split = setup_split(tmp_path)
    p = tmp_path / "pt.jsonl"
    preds(p, read(split)["test"], label_of(rows))
    ev = tmp_path / "e.md"
    ev.write_text("e")
    run(
        "metrics",
        "--split",
        "test",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        p,
        "--evaluator",
        ev,
    )
    assert run("split", "--labels", labels, "--out", split, "--fresh-test").returncode == 1


# --------------------------------------------------------------------- ci


def ci_setup(tmp_path, n_pass, n_fail, k_pass, k_fail, m_prod, prod_pass_rate, *, seed=1):
    """Builds a manual split with all ids in test plus preds with given hits."""
    rows = label_rows(n_pass, n_fail)
    labels = tmp_path / "fm.jsonl"
    write_jsonl(labels, rows)
    ids = [r["trace_id"] for r in rows]
    split = tmp_path / "fm.split.json"
    make_split(split, rows, {"test": ids})
    wrong = {f"p{i:04d}" for i in range(k_pass, n_pass)} | {
        f"f{i:04d}" for i in range(k_fail, n_fail)
    }
    tp = tmp_path / "test-preds.jsonl"
    preds(tp, ids, label_of(rows), wrong)
    rng = random.Random(seed)
    pp = tmp_path / "prod-preds.jsonl"
    write_jsonl(
        pp,
        [
            {"trace_id": f"q{i}", "result": "Pass" if rng.random() < prod_pass_rate else "Fail"}
            for i in range(m_prod)
        ],
    )
    ev = tmp_path / "e.md"
    ev.write_text("e")
    state = tmp_path / "fm.state.json"
    state.write_text(
        json.dumps(
            {
                "test_opened": "2026-01-01T00:00:00Z",
                "evaluator_sha256": hashlib.sha256(b"e").hexdigest(),
                "test_history": [],
            }
        )
    )
    return labels, split, tp, pp, ev


def run_ci(labels, split, tp, pp, ev, *extra):
    return run(
        "ci",
        "--labels",
        labels,
        "--splitfile",
        split,
        "--test-preds",
        tp,
        "--prod-preds",
        pp,
        "--evaluator",
        ev,
        *extra,
    )


def test_ci_output_fields_and_point_estimate(tmp_path):
    args = ci_setup(tmp_path, 40, 40, 36, 34, 200, 0.7)
    r = run_ci(*args, "--n-boot", 300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert set(out) == {"theta", "lo", "hi", "p_obs", "n_prod", "n_boot", "n_dropped", "seed"}
    d = 0.9 + 0.85 - 1
    p_obs = out["p_obs"]
    assert out["theta"] == pytest.approx(min(1, max(0, (p_obs + 0.85 - 1) / d)))
    assert out["lo"] <= out["theta"] <= out["hi"] + 1e-9
    assert out["n_prod"] == 200 and out["n_boot"] == 300 and out["seed"] == 0


def test_ci_same_seed_same_result_other_seed_differs(tmp_path):
    args = ci_setup(tmp_path, 40, 40, 36, 34, 200, 0.7)
    a = run_ci(*args, "--n-boot", 300, "--seed", 5).stdout
    b = run_ci(*args, "--n-boot", 300, "--seed", 5).stdout
    c = run_ci(*args, "--n-boot", 300, "--seed", 6).stdout
    assert a == b and a != c


def test_ci_default_n_boot_is_constant(tmp_path):
    args = ci_setup(tmp_path, 20, 20, 18, 17, 50, 0.7)
    out = json.loads(run_ci(*args).stdout)
    assert out["n_boot"] == ES.BOOTSTRAP_N == 2000


def fixed_p_obs_width(n_pass, k_pass, n_fail, k_fail, p_obs, n_boot, seed):
    """Reference bootstrap that holds p_obs fixed (the upstream flaw)."""
    rng = random.Random(seed)
    pass_hits = [1] * k_pass + [0] * (n_pass - k_pass)
    fail_hits = [1] * k_fail + [0] * (n_fail - k_fail)
    thetas = []
    for _ in range(n_boot):
        tpr = sum(rng.choices(pass_hits, k=n_pass)) / n_pass
        tnr = sum(rng.choices(fail_hits, k=n_fail)) / n_fail
        d = tpr + tnr - 1
        if d <= 1e-6:
            continue
        thetas.append(min(1, max(0, (p_obs + tnr - 1) / d)))
    thetas.sort()
    lo = thetas[max(0, math.ceil(0.025 * len(thetas)) - 1)]
    hi = thetas[math.ceil(0.975 * len(thetas)) - 1]
    return hi - lo


def test_p_obs_resampling_widens_ci(tmp_path):
    args = ci_setup(tmp_path, 100, 100, 90, 85, 50, 0.6)
    out = json.loads(run_ci(*args, "--n-boot", 1000).stdout)
    ref = fixed_p_obs_width(100, 90, 100, 85, out["p_obs"], 1000, 0)
    assert out["hi"] - out["lo"] > ref


def test_resamples_with_tiny_d_are_dropped_and_counted(tmp_path):
    args = ci_setup(tmp_path, 10, 10, 6, 6, 50, 0.5)  # d = 0.2, some resamples hit d <= 1e-6
    out = json.loads(run_ci(*args, "--n-boot", 400).stdout)
    assert 0 < out["n_dropped"] < out["n_boot"] / 2


def test_more_than_half_dropped_exit_3(tmp_path):
    # TPR 4/9, TNR 7/12: about 47 percent of resamples have d <= 1e-6, so a small
    # n_boot crosses one half for some seeds.
    args = ci_setup(tmp_path, 9, 12, 4, 7, 10, 0.5)
    codes = {s: run_ci(*args, "--n-boot", 5, "--seed", s) for s in range(60)}
    failing = [r for r in codes.values() if r.returncode == 3]
    assert failing and failing[0].stderr.count("\n") == 1
    assert all(r.returncode in (0, 3) for r in codes.values())


def test_ci_undefined_point_estimate_exit_3(tmp_path):
    args = ci_setup(tmp_path, 20, 20, 10, 10, 50, 0.5)  # TPR + TNR - 1 = 0
    assert run_ci(*args).returncode == 3


def test_ci_exit_4_on_other_evaluator(tmp_path):
    labels, split, tp, pp, ev = ci_setup(tmp_path, 20, 20, 18, 17, 50, 0.7)
    other = tmp_path / "other.md"
    other.write_text("different")
    assert run_ci(labels, split, tp, pp, other).returncode == 4


def test_ci_requires_opened_test_set(tmp_path):
    args = ci_setup(tmp_path, 20, 20, 18, 17, 50, 0.7)
    (tmp_path / "fm.state.json").unlink()
    assert run_ci(*args).returncode == 1


def test_ci_duplicate_prod_id_exit_1(tmp_path):
    labels, split, tp, pp, ev = ci_setup(tmp_path, 20, 20, 18, 17, 50, 0.7)
    lines = pp.read_text().splitlines()
    pp.write_text("\n".join(lines + [lines[0]]) + "\n")
    assert run_ci(labels, split, tp, pp, ev).returncode == 1


def test_ci_100k_pairs_within_time_limit(tmp_path):
    n = 50_000
    labels, split, tp, pp, ev = ci_setup(tmp_path, n, n, int(n * 0.9), int(n * 0.85), 10_000, 0.6)
    start = time.perf_counter()
    r = run_ci(labels, split, tp, pp, ev, "--n-boot", 200)
    assert r.returncode == 0, r.stderr
    assert time.perf_counter() - start < HOSTILE_LIMIT_S


# ------------------------------------------------------------ lever table


def delta_method_width(p_obs, tpr, tnr, n_per_class):
    """Delta-method CI width for theta with p_obs known (spec section 5.6)."""
    d = tpr + tnr - 1
    theta = (p_obs + tnr - 1) / d
    var_tpr = tpr * (1 - tpr) / n_per_class
    var_tnr = tnr * (1 - tnr) / n_per_class
    se = math.sqrt((theta / d) ** 2 * var_tpr + ((1 - theta) / d) ** 2 * var_tnr)
    return 2 * 1.96 * se


@pytest.mark.parametrize(
    "p_obs,base,tpr_up,tnr_up",
    [(0.80, 0.416, 0.309, 0.390), (0.30, 0.364, 0.341, 0.280)],
)
def test_lever_table_reproduces(p_obs, base, tpr_up, tnr_up):
    n = 20
    assert delta_method_width(p_obs, 0.85, 0.85, n) == pytest.approx(base, abs=0.005)
    assert delta_method_width(p_obs, 0.90, 0.85, n) == pytest.approx(tpr_up, abs=0.005)
    assert delta_method_width(p_obs, 0.85, 0.90, n) == pytest.approx(tnr_up, abs=0.005)


# ------------------------------------------------------------- end to end


def test_end_to_end_on_100_label_fixture(tmp_path):
    labels = tmp_path / "fm.jsonl"
    labels.write_text(FIXTURE_LABELS.read_text())
    rows = [json.loads(line) for line in labels.read_text().splitlines()]
    lab = label_of(rows)
    split = tmp_path / "fm.split.json"
    assert run("split", "--labels", labels, "--out", split).returncode == 0
    assert run("check", "--labels", labels, "--splitfile", split).returncode == 0
    doc = read(split)
    ev = tmp_path / "judge.md"
    ev.write_text("judge")
    dp, tp, pp = (tmp_path / f"preds-{s}.jsonl" for s in ("dev", "test", "prod"))
    preds(dp, doc["dev"], lab, set(doc["dev"][::9]))
    preds(tp, doc["test"], lab, set(doc["test"][::10]))
    write_jsonl(
        pp, [{"trace_id": f"q{i}", "result": "Pass" if i % 3 else "Fail"} for i in range(300)]
    )
    m = run(
        "metrics",
        "--split",
        "dev",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        dp,
        "--evaluator",
        ev,
    )
    assert m.returncode == 0, m.stderr
    t = run(
        "metrics",
        "--split",
        "test",
        "--splitfile",
        split,
        "--labels",
        labels,
        "--preds",
        tp,
        "--evaluator",
        ev,
    )
    assert t.returncode == 0, t.stderr
    c = run_ci(labels, split, tp, pp, ev, "--n-boot", 200)
    assert c.returncode == 0, c.stderr
    assert 0 <= json.loads(c.stdout)["theta"] <= 1
