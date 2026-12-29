#!/usr/bin/env python3
"""Local review server for LLM traces (error analysis and labeling).

Subcommands: inspect, prepare, serve, stop, push, counts, selftest. The server binds
127.0.0.1 only, serves the plugin's own static assets, and keeps all state as JSON files
inside one session directory (plus the labels file in labeling mode). It uses the Python
standard library only and makes no outbound connections (``push`` and ``selftest`` talk to
the local server).

Example:
    review_server.py inspect evals/traces/real.jsonl
    review_server.py prepare evals/traces/real.jsonl --dir evals/taxonomy/session
    review_server.py serve --traces evals/traces/real.jsonl --dir evals/taxonomy/session
"""

import argparse
import json
import os
import random
import re
import secrets
import signal
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import render

# ---- Constants -------------------------------------------------------------------------

HOST = "127.0.0.1"  # the only bind address; there is no --host flag
MAX_BODY = 1024 * 1024  # largest accepted POST body (1 MiB, chosen limit)
MAX_LINE_BYTES = 8 * 1024 * 1024  # largest accepted JSONL line (chosen; rejects 50 MB lines)
DRAIN_LIMIT = 8 * MAX_BODY  # bytes read and discarded on a 413 so the client sees the reply
DEFAULT_IDLE_TIMEOUT = 1800.0  # seconds without a request before the server exits
WATCHDOG_TICK = 0.2  # seconds between idle checks
REPRESENTATIVES_PER_CLUSTER = 5  # ids per cluster kept in graph.json
SESSION_FILES = ("token", "server.json", "watch-state.json")  # git-ignored session files
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ASSET_TYPES = {  # allowlist: file name -> content type
    "index.html": "text/html; charset=utf-8",
    "app.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
}
# Fixed file name -> path map. A request name is only a key here, never joined into a path.
ASSET_FILES = {name: ASSETS_DIR / name for name in ASSET_TYPES}
SECURITY_HEADERS = (
    (
        "Content-Security-Policy",
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'none'; base-uri 'none'; frame-ancestors 'none'",
    ),
    ("X-Content-Type-Options", "nosniff"),
    ("Cache-Control", "no-store"),
)
API_NAMES = (
    "session", "reviewed", "config", "samples", "annotations", "graph", "patterns",
    "suggestions", "labels",
)  # fmt: skip
PUSH_KINDS = ("samples", "patterns", "suggestions")
LABELS = ("Pass", "Fail", "Defer")
LABEL_SOURCES = ("random", "cluster", "suggestion", "breadth")
TEST_ELIGIBLE = ("random", "cluster")  # LLM-proposed sources (suggestion, breadth) are not
DEFAULT_SOURCE = "breadth"  # source for a label on a trace outside samples (not test-eligible)
FM_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
WRITE_LOCK = threading.Lock()  # one lock for every write (spec section 6.2)


class SchemaError(ValueError):
    """Raised when a document does not match its schema (HTTP 400)."""


class ConfigError(ValueError):
    """Raised when a custom-layout config is invalid (serve exits 1)."""


class NotFound(LookupError):
    """Raised when a requested trace, file, or route does not exist (HTTP 404)."""


# ---- Schemas (section 4.0) --------------------------------------------------------------


def _enum(*vals):
    return ("enum", vals)


def _list(item):
    return ("list", item)


def _obj(req, opt=None, extra=False):
    return ("obj", req, opt or {}, extra)


ANY = ("any",)
STEP = _obj(
    {
        "role": _enum("user", "assistant", "tool", "system"),
        "type": _enum("message", "tool_call", "tool_result", "thinking"),
        "content": str,
    },
    {"name": str},
)
TRACE = _obj(
    {"id": str},
    {
        "input": ANY, "output": ANY, "steps": _list(STEP), "metadata": _obj({}, {}, True),
        "source": _enum("real", "synthetic"), "tuple_id": str,
    },
    extra=True,
)  # fmt: skip
SAMPLE = _obj(
    {"trace_id": str, "reason": _enum("cluster", "random", "breadth", "suggestion")},
    {"cluster": int},
)
SAMPLES = _obj({"samples": _list(SAMPLE)})
GRAPH = _obj(
    {
        "seed": int,
        "k": int,
        "nodes": _list(_obj({"trace_id": str, "x": float, "y": float, "cluster": int})),
        "clusters": _list(_obj({"id": int, "size": int, "representative_ids": _list(str)})),
    }
)
EXAMPLE = _obj({"trace_id": str, "quote": str})
PATTERNS = _obj(
    {
        "failure_modes": _list(
            _obj(
                {
                    "id": str, "name": str, "definition": str, "examples": _list(EXAMPLE),
                    "count": int,
                }
            )
        )
    }
)  # fmt: skip
REVIEWED = _obj({"reviewed": _list(str)})
ANNOTATION = _obj(
    {
        "id": str, "trace_id": str, "step": int, "quote": str, "occurrence": int, "note": str,
        "created": str,
    }
)  # fmt: skip
ANNOTATIONS = _obj({"annotations": _list(ANNOTATION)})
SUGGESTION = _obj(
    {
        "id": str, "trace_id": str, "step": int, "quote": str, "occurrence": int,
        "failure_mode_id": str, "reason": str,
        "state": _enum("pending", "accepted", "dismissed"),
    }
)  # fmt: skip
SUGGESTIONS = _obj({"suggestions": _list(SUGGESTION)})
LABEL_LINE = _obj(
    {
        "trace_id": str, "failure_mode": str, "label": _enum(*LABELS), "borderline": bool,
        "source": _enum(*LABEL_SOURCES), "note": str, "labeler": str, "ts": str,
    }
)  # fmt: skip
LABEL_POST = _obj(
    {"trace_id": str, "label": _enum(*LABELS)},
    {"borderline": bool, "note": str, "labeler": str},
)
CONFIG = _obj(
    {
        "schema_version": _enum(1),
        "unit": _enum("record"),
        "id_field": str,
        "fields": _list(
            _obj({"path": str, "label": str, "display": _enum("text", "markdown", "code", "json")})
        ),
        "labels": _list(_enum(*LABELS)),
    }
)
# session file name -> (schema, empty default) for every document the server owns
DOCS = {
    "samples.json": (SAMPLES, {"samples": []}),
    "graph.json": (GRAPH, None),
    "patterns.json": (PATTERNS, {"failure_modes": []}),
    "reviewed.json": (REVIEWED, {"reviewed": []}),
    "annotations.json": (ANNOTATIONS, {"annotations": []}),
    "suggestions.json": (SUGGESTIONS, {"suggestions": []}),
}


def check(val, spec, where="body"):
    """Validate ``val`` against a schema spec.

    Args:
        val: Parsed JSON value.
        spec: A Python type (str, int, float, bool) or a tuple built by ``_enum``,
            ``_list``, ``_obj``, or ``ANY``.
        where: Path used in error messages.

    Raises:
        SchemaError: When the value has a wrong type, a missing field, or an unknown key
            (unless the object spec allows extra keys).

    Example:
        >>> check({"reviewed": ["a"]}, REVIEWED)
    """
    if isinstance(spec, type):
        ok = isinstance(val, spec) and (spec is bool or not isinstance(val, bool))
        ok = ok or (spec is float and isinstance(val, int) and not isinstance(val, bool))
        if not ok:
            raise SchemaError(f"{where}: expected {spec.__name__}")
        return
    kind = spec[0]
    if kind == "any":
        return
    if kind == "enum":
        if val not in spec[1]:
            raise SchemaError(f"{where}: must be one of {list(spec[1])}")
    elif kind == "list":
        if not isinstance(val, list):
            raise SchemaError(f"{where}: expected list")
        for i, item in enumerate(val):
            check(item, spec[1], f"{where}[{i}]")
    else:  # obj
        _, req, opt, extra = spec
        if not isinstance(val, dict):
            raise SchemaError(f"{where}: expected object")
        for key in req:
            if key not in val:
                raise SchemaError(f"{where}: missing key '{key}'")
        for key, item in val.items():
            if key in req:
                check(item, req[key], f"{where}.{key}")
            elif key in opt:
                check(item, opt[key], f"{where}.{key}")
            elif not extra:
                raise SchemaError(f"{where}: unknown key '{key}'")


# ---- File helpers -----------------------------------------------------------------------


def _write_unlocked(path, text):
    """Write ``text`` to ``path`` through a temp file and os.replace (caller holds the lock)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def atomic_write(path, text):
    """Write a file atomically under the global write lock.

    Args:
        path: Target path (Path). Parent directories are created.
        text: Full file content.

    Raises:
        OSError: When the temp file cannot be written or replaced. The target is unchanged
            and the temp file is removed.
    """
    with WRITE_LOCK:
        _write_unlocked(Path(path), text)


def read_jsonl(path, parse=True):
    """Read a JSONL file, rejecting any line over ``MAX_LINE_BYTES`` before parsing.

    Args:
        path: File path.
        parse: When False, only enforce the size cap and return raw lines.

    Returns:
        A list of ``(line_number, value)`` pairs. Blank lines are skipped.

    Raises:
        SchemaError: On an oversize line or invalid JSON (message names the line number).
    """
    out = []
    with open(path, "rb") as fh:
        n = 0
        while True:
            raw = fh.readline(MAX_LINE_BYTES + 1)
            if not raw:
                return out
            n += 1
            if len(raw) > MAX_LINE_BYTES and not raw.endswith(b"\n"):
                raise SchemaError(f"line {n}: longer than {MAX_LINE_BYTES} bytes")
            if not raw.strip():
                continue
            try:
                out.append((n, json.loads(raw) if parse else raw))
            except ValueError as exc:
                raise SchemaError(f"line {n}: invalid JSON ({exc})") from None


def resolve(obj, path):
    """Read a dotted path from nested dicts and lists (read-only, no code).

    Args:
        obj: Parsed JSON value.
        path: Dotted path such as ``input.query`` or ``steps.0.content``.

    Returns:
        ``(found, value)``. ``found`` is False when any segment does not resolve.

    Example:
        >>> resolve({"a": [{"b": 1}]}, "a.0.b")
        (True, 1)
    """
    cur = obj
    for seg in path.split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and seg.isdigit() and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return False, None
    return True, cur


def load_records(path, id_field=None):
    """Load and validate a trace file.

    Args:
        path: JSONL path, one record per line.
        id_field: Dotted path of the id for a custom layout. None means the standard trace
            schema (section 4.0), with ``id`` required.

    Returns:
        List of record dicts, in file order.

    Raises:
        SchemaError: On bad JSON, a schema violation, a missing id, or a duplicate id.
    """
    records, seen = [], set()
    for n, rec in read_jsonl(path):
        if id_field is None:
            check(rec, TRACE, f"line {n}")
            rid = rec["id"]
        else:
            if not isinstance(rec, dict):
                raise SchemaError(f"line {n}: expected object")
            found, rid = resolve(rec, id_field)
            if not found or not isinstance(rid, (str, int)) or isinstance(rid, bool):
                raise SchemaError(f"line {n}: id_field '{id_field}' is missing or not a string")
            rid = str(rid)
        if rid in seen:
            raise SchemaError(f"line {n}: duplicate id '{rid}'")
        seen.add(rid)
        records.append(rec)
    return records


def load_config(path, records):
    """Load a custom-layout field-mapping config and check it against the records.

    Args:
        path: Config JSON path.
        records: Records loaded with the config's ``id_field``.

    Returns:
        The validated config dict.

    Raises:
        ConfigError: On a schema violation, an empty field or label list, or a field path
            that resolves in no record.
    """
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        check(cfg, CONFIG, "config")
    except (ValueError, OSError) as exc:
        raise ConfigError(f"config {path}: {exc}") from None
    if not cfg["fields"] or not cfg["labels"]:
        raise ConfigError("config: fields and labels must not be empty")
    for field in cfg["fields"]:
        if not any(resolve(r, field["path"])[0] for r in records):
            raise ConfigError(f"config: path '{field['path']}' resolves in no record")
    return cfg


def record_id(rec, id_field):
    """Return the id of a record (``id`` for the standard layout, else ``id_field``)."""
    return str(rec["id"] if id_field is None else resolve(rec, id_field)[1])


# ---- Labels -----------------------------------------------------------------------------


def read_labels(path):
    """Read and validate a labels JSONL file. A missing file is an empty list."""
    if not Path(path).exists():
        return []
    lines = []
    for n, line in read_jsonl(path):
        check(line, LABEL_LINE, f"line {n}")
        lines.append(line)
    return lines


def resolve_labels(lines):
    """Apply last-line-wins per ``(trace_id, failure_mode)``.

    Args:
        lines: Validated label lines, oldest first.

    Returns:
        Dict mapping ``(trace_id, failure_mode)`` to the winning line.
    """
    return {(ln["trace_id"], ln["failure_mode"]): ln for ln in lines}


def summarize_labels(lines):
    """Count resolved labels. ``Defer`` is reported but excluded from class counts.

    Args:
        lines: Validated label lines, oldest first.

    Returns:
        Dict with ``Pass``, ``Fail``, ``Defer``, ``borderline``, ``by_source`` (per source:
        Pass and Fail), and ``test_eligible`` (Pass and Fail from random and cluster picks).
    """
    out = {"Pass": 0, "Fail": 0, "Defer": 0, "borderline": 0}
    by_source = {s: {"Pass": 0, "Fail": 0} for s in LABEL_SOURCES}
    for ln in resolve_labels(lines).values():
        out[ln["label"]] += 1
        out["borderline"] += ln["borderline"]
        if ln["label"] != "Defer":
            by_source[ln["source"]][ln["label"]] += 1
    out["by_source"] = by_source
    out["test_eligible"] = {
        c: sum(by_source[s][c] for s in TEST_ELIGIBLE) for c in ("Pass", "Fail")
    }
    return out


# ---- App logic --------------------------------------------------------------------------


def _text(s):
    """Return a plain text inline node."""
    return {"t": "text", "c": s}


def _pre(s):
    """Return a verbatim block (a ``pre`` with one text node)."""
    return [{"t": "pre", "c": [_text(s)]}]


def _hl_ids(tree):
    """Collect the ids of ``mark`` (highlight) nodes present in a block tree."""
    found = set()
    for node in tree:
        if isinstance(node, dict):
            if node.get("t") == "mark":
                found.add(node.get("id"))
            if isinstance(node.get("c"), list):
                found |= _hl_ids(node["c"])
    return found


def _json_text(value):
    return value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class App:
    """State and endpoint logic of one review server (no HTTP code)."""

    def __init__(self, records, dir, token, labeling=False, failure_mode=None, labels_path=None,
                 config=None):  # fmt: skip
        """Create the app.

        Args:
            records: Loaded records (see ``load_records``).
            dir: Session directory (Path). All session documents live here.
            token: Per-run CSRF token.
            labeling: True for labeling mode.
            failure_mode: Failure mode id (labeling mode).
            labels_path: Labels JSONL path (labeling mode).
            config: Validated custom-layout config, or None for the standard layout.
        """
        self.dir, self.token = Path(dir), token
        self.labeling, self.failure_mode = labeling, failure_mode
        self.labels_path = Path(labels_path) if labels_path else None
        self.config = config
        self.id_field = config["id_field"] if config else None
        self.records = records
        self.by_id = {record_id(r, self.id_field): r for r in records}

    # -- documents --
    def read_doc(self, name):
        """Read a session document, validated. A missing file gives its empty default."""
        schema, default = DOCS[name]
        path = self.dir / name
        if not path.exists():
            if default is None:
                raise NotFound(f"{name} does not exist; run prepare")
            return json.loads(json.dumps(default))
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise SchemaError(f"{name}: invalid JSON ({exc})") from None
        check(doc, schema, name)
        return doc

    def write_doc(self, name, doc):
        """Validate and atomically write a session document."""
        check(doc, DOCS[name][0], name)
        atomic_write(self.dir / name, json.dumps(doc, indent=2) + "\n")

    def _known(self, ids, where):
        for tid in ids:
            if tid not in self.by_id:
                raise SchemaError(f"{where}: unknown trace id '{tid}'")

    def _unique(self, items, where):
        ids = [i["id"] for i in items]
        if len(ids) != len(set(ids)):
            raise SchemaError(f"{where}: duplicate id")

    # -- GET --
    def get_session(self):
        return {"token": self.token}

    def get_config(self):
        cfg = {
            "layout": "custom" if self.config else "standard",
            "labeling": self.labeling,
            "failure_mode": self.failure_mode,
            "labels": self.config["labels"] if self.config else list(LABELS),
        }
        if self.config:
            cfg.update(fields=self.config["fields"], unit="record", id_field=self.id_field)
        return cfg

    def get_samples(self):
        doc = self.read_doc("samples.json")
        if not doc["samples"] and self.labeling:
            # ponytail: no pushed samples in labeling mode means a seeded shuffle of all ids,
            # labeled "random" (it is). Upgrade: require prepare when stratification matters.
            ids = list(self.by_id)
            random.Random(0).shuffle(ids)
            doc = {"samples": [{"trace_id": i, "reason": "random"} for i in ids]}
        doc["total"] = len(self.by_id)
        return doc

    def get_reviewed(self):
        return self.read_doc("reviewed.json")

    def get_annotations(self):
        return self.read_doc("annotations.json")

    def get_graph(self):
        return self.read_doc("graph.json")

    def get_patterns(self):
        return self.read_doc("patterns.json")

    def _visible_suggestions(self):
        """Suggestions for traces the human marked reviewed (removes anchoring)."""
        reviewed = set(self.read_doc("reviewed.json")["reviewed"])
        return [s for s in self.read_doc("suggestions.json")["suggestions"]
                if s["trace_id"] in reviewed]  # fmt: skip

    def get_suggestions(self):
        return {"suggestions": self._visible_suggestions()}

    def get_labels(self):
        if not self.labeling:
            raise NotFound("labels exist only in labeling mode")
        lines = [ln for ln in read_labels(self.labels_path)
                 if ln["failure_mode"] == self.failure_mode]  # fmt: skip
        resolved = resolve_labels(lines)
        counts = summarize_labels(lines)
        queue = [s["trace_id"] for s in self.get_samples()["samples"]]
        counts["unlabeled"] = sum(1 for t in queue if (t, self.failure_mode) not in resolved)
        return {
            "failure_mode": self.failure_mode,
            "labels": {k[0]: v for k, v in resolved.items()},
            "counts": counts,
        }

    # -- trace view --
    def _steps(self, rec):
        """Return display steps: ``{role, type, name, text, verbatim}``."""
        if rec.get("steps"):
            return [
                {"role": s["role"], "type": s["type"], "name": s.get("name"),
                 "text": s["content"], "verbatim": s["type"] in ("tool_call", "tool_result")}
                for s in rec["steps"]
            ]  # fmt: skip
        out = []
        for key, role in (("input", "user"), ("output", "assistant")):
            if key in rec:
                val = rec[key]
                out.append({"role": role, "type": "message", "name": None,
                            "text": _json_text(val), "verbatim": not isinstance(val, str)})  # fmt: skip
        return out

    def _blocks(self, text, display):
        if display in ("code", "json"):
            return _pre(text)
        if display == "text":
            return [{"t": "p", "c": [_text(text)]}]
        return render.render(text)

    def get_trace(self, tid):
        """Return a trace as a pre-rendered block tree with highlight spans applied."""
        rec = self.by_id.get(tid)
        if rec is None:
            raise NotFound(f"unknown trace id '{tid}'")
        if self.config:
            fields = []
            for f in self.config["fields"]:
                found, val = resolve(rec, f["path"])
                if f["display"] == "json":
                    text = json.dumps(val, indent=2, ensure_ascii=False)
                else:
                    text = _json_text(val)
                fields.append({"label": f["label"], "display": f["display"], "missing": not found,
                               "blocks": self._blocks(text, f["display"]) if found else []})  # fmt: skip
            return {"id": tid, "layout": "custom", "fields": fields}
        visible = [dict(s, kind="suggestion") for s in self._visible_suggestions()
                   if s["trace_id"] == tid and s["state"] != "dismissed"]  # fmt: skip
        anns = [dict(a, kind="annotation") for a in self.read_doc("annotations.json")["annotations"]
                if a["trace_id"] == tid]  # fmt: skip
        steps, anchored = [], set()
        for i, st in enumerate(self._steps(rec)):
            tree = _pre(st["text"]) if st["verbatim"] else render.render(st["text"])
            hls = [{"id": h["id"], "quote": h["quote"], "occurrence": h["occurrence"],
                    "kind": h["kind"]} for h in anns + visible if h["step"] == i and h["quote"]]  # fmt: skip
            if hls:
                tree = render.apply_highlights(tree, hls)
                anchored |= _hl_ids(tree)
            steps.append({"index": i, "role": st["role"], "type": st["type"], "name": st["name"],
                          "blocks": tree})  # fmt: skip
        notes = [dict(a, anchored=a["step"] == -1 or a["id"] in anchored)
                 for a in anns]  # fmt: skip
        for a in notes:
            a.pop("kind")
        meta = {k: rec[k] for k in ("source", "tuple_id", "metadata") if k in rec}
        return {"id": tid, "layout": "standard", "meta": meta, "steps": steps,
                "annotations": notes, "suggestions": [
                    {k: v for k, v in s.items() if k != "kind"} for s in visible]}  # fmt: skip

    # -- POST --
    def post_reviewed(self, doc):
        check(doc, REVIEWED)
        self._known(doc["reviewed"], "reviewed")
        self.write_doc("reviewed.json", {"reviewed": list(dict.fromkeys(doc["reviewed"]))})
        return {"ok": True}

    def post_annotations(self, doc):
        check(doc, ANNOTATIONS)
        self._known([a["trace_id"] for a in doc["annotations"]], "annotations")
        self._unique(doc["annotations"], "annotations")
        for a in doc["annotations"]:
            if a["step"] < -1 or a["occurrence"] < 0:
                raise SchemaError("annotations: step must be -1 or more, occurrence 0 or more")
        self.write_doc("annotations.json", doc)
        return {"ok": True}

    def post_samples(self, doc):
        check(doc, SAMPLES)
        self._known([s["trace_id"] for s in doc["samples"]], "samples")
        self.write_doc("samples.json", doc)
        return {"ok": True}

    def post_patterns(self, doc):
        check(doc, PATTERNS)
        self.write_doc("patterns.json", doc)
        return {"ok": True}

    def post_suggestions(self, doc):
        """Merge suggestions by id (never delete), so parallel scanners do not clobber."""
        check(doc, SUGGESTIONS)
        self._known([s["trace_id"] for s in doc["suggestions"]], "suggestions")
        self._unique(doc["suggestions"], "suggestions")
        with WRITE_LOCK:
            merged = {s["id"]: s for s in self.read_doc("suggestions.json")["suggestions"]}
            merged.update({s["id"]: s for s in doc["suggestions"]})
            full = {"suggestions": list(merged.values())}
            check(full, SUGGESTIONS, "suggestions.json")
            _write_unlocked(self.dir / "suggestions.json", json.dumps(full, indent=2) + "\n")
        return {"ok": True, "count": len(full["suggestions"])}

    def post_labels(self, doc):
        """Append one label line. Source comes from the sample list, not from the client."""
        if not self.labeling:
            raise NotFound("labels exist only in labeling mode")
        check(doc, LABEL_POST)
        self._known([doc["trace_id"]], "label")
        if doc["label"] not in self.get_config()["labels"]:
            raise SchemaError(f"label: '{doc['label']}' is not allowed by the config")
        reasons = {s["trace_id"]: s["reason"] for s in self.get_samples()["samples"]}
        line = {
            "trace_id": doc["trace_id"], "failure_mode": self.failure_mode, "label": doc["label"],
            "borderline": doc.get("borderline", False),
            "source": reasons.get(doc["trace_id"], DEFAULT_SOURCE),
            "note": doc.get("note", ""), "labeler": doc.get("labeler", "human"), "ts": _now(),
        }  # fmt: skip
        check(line, LABEL_LINE, "label")
        with WRITE_LOCK:
            old = self.labels_path.read_text(encoding="utf-8") if self.labels_path.exists() else ""
            if old and not old.endswith("\n"):
                old += "\n"
            _write_unlocked(self.labels_path, old + json.dumps(line) + "\n")
        return {"ok": True, "label": line}


# ---- HTTP -------------------------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    """Request handler: guards first, then routing to ``App`` methods."""

    server_version = "evals-review"

    def log_message(self, *args):  # never log request lines (they can carry trace ids)
        pass

    def end_headers(self):
        for key, val in SECURITY_HEADERS:
            self.send_header(key, val)
        super().end_headers()

    def _send(self, status, body, ctype):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj).encode(), "application/json; charset=utf-8")

    def _err(self, status, msg):
        self._json(status, {"error": msg})

    def _host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"{HOST}:{port}", f"localhost:{port}")

    def _post_guards(self):
        """Run the POST guards in order. Return ``(status, message)`` on failure, else None."""
        origin = self.headers.get("Origin")
        if origin is not None and origin != f"http://{self.headers.get('Host')}":
            return 403, "bad origin"
        sent = self.headers.get("X-Evals-Token") or ""
        if not secrets.compare_digest(sent.encode(), self.server.app.token.encode()):
            return 403, "bad token"
        if self.headers.get_content_type() != "application/json":
            return 415, "content type must be application/json"
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return 400, "Content-Length required"
        if length < 0:
            return 400, "bad Content-Length"
        if length > MAX_BODY:
            left = min(length, DRAIN_LIMIT)
            while left > 0:  # read and drop, so the client can read the 413
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)
            return 413, f"body over {MAX_BODY} bytes"
        return None

    def _dispatch(self, method):
        self.server.touch()
        if not self._host_ok():
            return self._err(403, "bad host")
        path = urllib.parse.urlsplit(self.path).path
        app = self.server.app
        if method == "GET" and (path == "/" or path.startswith("/assets/")):
            name = "index.html" if path == "/" else urllib.parse.unquote(path[len("/assets/") :])
            asset = ASSET_FILES.get(name)
            if asset is None:
                return self._err(404, "not found")
            return self._send(200, asset.read_bytes(), ASSET_TYPES[name])
        prefix = "/api/traces/"
        if path.startswith(prefix):
            if method != "GET":
                return self._err(405, "method not allowed")
            return self._call(lambda: app.get_trace(urllib.parse.unquote(path[len(prefix) :])))
        name = path[len("/api/") :] if path.startswith("/api/") else None
        if name not in API_NAMES:
            return self._err(404, "not found")
        fn = getattr(app, f"{method.lower()}_{name}", None)
        if fn is None:
            return self._err(405, "method not allowed")
        if method == "GET":
            return self._call(fn)
        failed = self._post_guards()
        if failed:
            return self._err(*failed)
        try:
            doc = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        except ValueError:
            return self._err(400, "invalid JSON")
        return self._call(lambda: fn(doc))

    def _call(self, fn):
        try:
            return self._json(200, fn())
        except SchemaError as exc:
            return self._err(400, str(exc))
        except NotFound as exc:
            return self._err(404, str(exc))
        except Exception:  # noqa: BLE001 - one generic reply; never echo internals or bodies
            return self._err(500, "internal error")

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch(self.command)

    do_DELETE = do_PATCH = do_HEAD = do_PUT


class ReviewServer(ThreadingHTTPServer):
    """HTTP server bound to 127.0.0.1 with an idle clock and cleanup of session files."""

    daemon_threads = True

    def __init__(self, app, port=0):
        super().__init__((HOST, port), Handler)
        self.app = app
        self.last_request = time.monotonic()

    def touch(self):
        """Record request activity for the idle timeout."""
        self.last_request = time.monotonic()

    def cleanup(self):
        """Remove ``server.json`` and ``token``. Safe to call twice."""
        for name in ("server.json", "token"):
            try:
                (self.app.dir / name).unlink()
            except FileNotFoundError:
                pass


def write_gitignore(session_dir):
    """Add the session files to the ignore file of the evals folder.

    For ``<evals>/taxonomy/session`` the entries go in ``<evals>/.gitignore``. For any other
    directory they go in ``<dir>/.gitignore``.

    Args:
        session_dir: Session directory (Path).
    """
    d = Path(session_dir).resolve()
    if d.parts[-2:] == ("taxonomy", "session"):
        root, prefix = d.parent.parent, "taxonomy/session/"
    else:
        root, prefix = d, ""
    gi = root / ".gitignore"
    have = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    add = [prefix + n for n in SESSION_FILES if prefix + n not in have]
    if add:
        atomic_write(gi, "\n".join(have + add) + "\n")


def make_server(traces, dir, port=0, labeling=False, failure_mode=None, labels=None, config=None):
    """Load inputs, write the token and ``server.json``, and bind the server.

    Args:
        traces: Trace JSONL path.
        dir: Session directory.
        port: Port to bind. 0 picks a free port.
        labeling: Enable labeling mode.
        failure_mode: Failure mode id (labeling mode).
        labels: Labels JSONL path (labeling mode).
        config: Custom-layout config path (labeling mode).

    Returns:
        A bound ``ReviewServer``. Call ``serve_forever`` to run it.

    Raises:
        SchemaError: On an invalid trace file or session document.
        ConfigError: On an invalid config or option combination.
    """
    if labeling and not (failure_mode and labels):
        raise ConfigError("--labeling needs --failure-mode and --labels")
    if not labeling and (failure_mode or labels or config):
        raise ConfigError("--failure-mode, --labels, and --config need --labeling")
    if failure_mode and not FM_ID.match(failure_mode):
        raise ConfigError("--failure-mode must be a kebab-case id")
    session = Path(dir)
    session.mkdir(parents=True, exist_ok=True)
    cfg = None
    if config:
        try:
            id_field = json.loads(Path(config).read_text(encoding="utf-8")).get("id_field")
        except (ValueError, OSError, AttributeError) as exc:
            raise ConfigError(f"config {config}: {exc}") from None
        if not isinstance(id_field, str):
            raise ConfigError("config: id_field must be a string")
        cfg = load_config(config, load_records(traces, id_field))
    records = load_records(traces, cfg["id_field"] if cfg else None)
    token = secrets.token_urlsafe(32)
    app = App(records, session, token, labeling, failure_mode, labels, cfg)
    if labeling:
        read_labels(app.labels_path)  # fail at startup on a corrupt labels file
    for name in DOCS:  # fail at startup on a corrupt session document
        try:
            app.read_doc(name)
        except NotFound:
            pass
    server = ReviewServer(app, port)
    fd = os.open(session / "token", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(token)
    bound = server.server_address[1]
    info = {"url": f"http://{HOST}:{bound}/", "port": bound, "pid": os.getpid()}
    atomic_write(session / "server.json", json.dumps(info) + "\n")
    write_gitignore(session)
    return server


def run_server(server, idle_timeout):
    """Serve until idle timeout, SIGTERM, or SIGINT. Always removes the session files.

    Args:
        server: A ``ReviewServer``.
        idle_timeout: Seconds without a request before the server exits.
    """

    def stop_async(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()

    def watchdog():
        while time.monotonic() - server.last_request < idle_timeout:
            time.sleep(WATCHDOG_TICK)
        stop_async()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, stop_async)
        signal.signal(signal.SIGINT, stop_async)
    threading.Thread(target=watchdog, daemon=True).start()
    try:
        server.serve_forever(poll_interval=WATCHDOG_TICK)
    finally:
        server.cleanup()
        server.server_close()


# ---- CLI --------------------------------------------------------------------------------


def die(msg, code=1):
    """Print a one-line error to stderr and exit."""
    print(f"review_server.py: {msg}", file=sys.stderr)
    sys.exit(code)


def _median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else 0


def cmd_inspect(a):
    records = load_records(a.traces)
    fields = {}
    for r in records:
        for k in r:
            fields[k] = fields.get(k, 0) + 1
    print(f"records: {len(records)}")
    print("fields: " + ", ".join(f"{k} ({n})" for k, n in sorted(fields.items())))
    core = [k for k in ("input", "output", "steps") if k in fields]
    print(f"input/output/steps present: {', '.join(core) or 'none'}")
    for key, size in (
        ("input", lambda r: len(_json_text(r["input"])) if "input" in r else None),
        ("output", lambda r: len(_json_text(r["output"])) if "output" in r else None),
        ("steps", lambda r: len(r["steps"]) if "steps" in r else None),
    ):
        vals = [v for v in map(size, records) if v is not None]
        unit = "items" if key == "steps" else "chars"
        if vals:
            print(f"{key} {unit}: min {min(vals)}, median {_median(vals)}, max {max(vals)}")
    src = {}
    for r in records:
        src[r.get("source", "unset")] = src.get(r.get("source", "unset"), 0) + 1
    print("source: " + ", ".join(f"{k}={v}" for k, v in sorted(src.items())))


def cluster_features(rec):
    """Flatten a trace into the record shape ``cluster.cluster`` expects.

    Args:
        rec: A validated trace record.

    Returns:
        Dict with ``text`` (input, output, and step contents joined), ``steps`` (count), and
        ``tool_calls`` (count of ``tool_call`` steps).
    """
    steps = rec.get("steps") or []
    parts = [_json_text(rec[k]) for k in ("input", "output") if k in rec]
    parts += [st["content"] for st in steps]
    return {
        "text": "\n".join(parts),
        "steps": len(steps),
        "tool_calls": sum(1 for st in steps if st["type"] == "tool_call"),
    }


def cmd_prepare(a):
    import cluster  # imported here: only prepare needs it

    records = load_records(a.traces)
    if not records:
        die("no records in the trace file")
    feats = [cluster_features(r) for r in records]
    res = cluster.cluster(feats, k=a.k, seed=a.seed, max_cluster=a.max_cluster)
    reps_idx, random_idx = cluster.initial_sample_parts(feats, res, a.initial, a.seed)
    picks = reps_idx + random_idx
    ids = [r["id"] for r in records]
    labels = res["labels"]
    n_clusters = len(res["nearest"])
    reps = set(reps_idx)
    graph = {
        "seed": a.seed,
        "k": n_clusters,
        "nodes": [
            {
                "trace_id": ids[i],
                "x": float(res["coords"][i][0]),
                "y": float(res["coords"][i][1]),
                "cluster": int(labels[i]),
            }
            for i in range(len(ids))
        ],  # fmt: skip
        "clusters": [
            {
                "id": c,
                "size": sum(1 for lb in labels if lb == c),
                "representative_ids": [
                    ids[i] for i in res["nearest"][c][:REPRESENTATIVES_PER_CLUSTER]
                ],
            }
            for c in range(n_clusters)
        ],  # fmt: skip
    }
    samples = {"samples": [
        {"trace_id": ids[i], "reason": "cluster" if i in reps else "random",
         "cluster": int(labels[i])} for i in picks]}  # fmt: skip
    session = Path(a.dir)
    check(graph, GRAPH, "graph.json")
    check(samples, SAMPLES, "samples.json")
    atomic_write(session / "graph.json", json.dumps(graph, indent=2) + "\n")
    atomic_write(session / "samples.json", json.dumps(samples, indent=2) + "\n")
    print(f"wrote graph.json ({len(ids)} nodes, k={n_clusters}) and samples.json "
          f"({len(picks)} ids) in {session}")  # fmt: skip


def cmd_serve(a):
    server = make_server(a.traces, a.dir, a.port, a.labeling, a.failure_mode, a.labels, a.config)
    print(f"serving {json.loads((Path(a.dir) / 'server.json').read_text())['url']}", flush=True)
    run_server(server, a.idle_timeout)


def _read_info(session):
    try:
        return json.loads((Path(session) / "server.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        die(f"no running server: {Path(session) / 'server.json'} is missing or unreadable")


def cmd_stop(a):
    info = _read_info(a.dir)
    try:
        os.kill(int(info["pid"]), signal.SIGTERM)
    except ProcessLookupError:
        pass  # already gone; still remove the stale files
    for name in ("server.json", "token"):
        try:
            (Path(a.dir) / name).unlink()
        except FileNotFoundError:
            pass
    print("stopped")


def _http(method, url, token=None, body=None):
    """Return ``(status, headers, bytes)``. HTTP errors are returned, not raised."""
    req = urllib.request.Request(url, method=method, data=body)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Evals-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def cmd_push(a):
    info = _read_info(a.dir)
    try:
        token = (Path(a.dir) / "token").read_text(encoding="utf-8").strip()
        raw = Path(a.file).read_bytes()
        doc = json.loads(raw)
    except (OSError, ValueError) as exc:
        die(f"cannot read token or {a.file}: {exc}")
    if len(raw) > MAX_BODY:
        die(f"{a.file} is over {MAX_BODY} bytes")
    if isinstance(doc, list):  # accept a bare list, as a depth scanner returns it
        doc = {a.kind: doc}
    status, _, body = _http("POST", info["url"] + f"api/{a.kind}", token, json.dumps(doc).encode())
    if status != 200:
        die(f"push {a.kind} failed: HTTP {status} {body.decode(errors='replace')[:200]}")
    print(f"pushed {a.kind}: {body.decode()}")


def cmd_counts(a):
    try:
        lines = read_labels(a.labels)
    except (SchemaError, OSError) as exc:
        die(f"{a.labels}: {exc}")
    print(json.dumps(summarize_labels(lines), sort_keys=True))


def cmd_selftest(a):
    info = _read_info(a.dir)
    base = info["url"]

    def need(cond, msg):
        if not cond:
            die(f"selftest failed: {msg}")

    for name, (schema, _) in DOCS.items():  # every existing session document validates
        path = Path(a.dir) / name
        if path.exists():
            try:
                check(json.loads(path.read_text(encoding="utf-8")), schema, name)
            except (ValueError, OSError) as exc:
                die(f"selftest failed: {exc}")
    for path in ("", "assets/app.js", "assets/app.css", "api/config", "api/samples"):
        status, headers, _ = _http("GET", base + path)
        need(status == 200, f"GET /{path} gave HTTP {status}")
        need("script-src 'self'" in (headers.get("Content-Security-Policy") or ""),
             f"GET /{path} has no CSP header")  # fmt: skip
    _, _, body = _http("GET", base + "api/session")
    token = json.loads(body)["token"]
    _, _, body = _http("GET", base + "api/samples")
    samples = json.loads(body)["samples"]
    if samples:
        tid = urllib.parse.quote(samples[0]["trace_id"], safe="")
        status, _, _ = _http("GET", base + f"api/traces/{tid}")
        need(status == 200, f"GET /api/traces/<id> gave HTTP {status}")
    _, _, body = _http("GET", base + "api/reviewed")
    same = body
    status, _, _ = _http("POST", base + "api/reviewed", None, same)
    need(status == 403, f"POST without token gave HTTP {status}, expected 403")
    status, _, _ = _http("POST", base + "api/reviewed", token, same)
    need(status == 200, f"POST with token gave HTTP {status}")
    print("selftest ok")


def build_parser():
    """Build the argument parser. There is deliberately no ``--host`` option."""
    p = argparse.ArgumentParser(prog="review_server.py", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("inspect")
    s.add_argument("traces")
    s = sub.add_parser("prepare")
    s.add_argument("traces")
    s.add_argument("--dir", required=True)
    s.add_argument("--k", type=int, default=8)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--initial", type=int, default=20)
    s.add_argument("--max-cluster", type=int, default=2000)
    s = sub.add_parser("serve")
    s.add_argument("--traces", required=True)
    s.add_argument("--dir", required=True)
    s.add_argument("--port", type=int, default=0)
    s.add_argument("--idle-timeout", type=float, default=DEFAULT_IDLE_TIMEOUT)
    s.add_argument("--labeling", action="store_true")
    s.add_argument("--failure-mode")
    s.add_argument("--labels")
    s.add_argument("--config")
    s = sub.add_parser("stop")
    s.add_argument("--dir", required=True)
    s = sub.add_parser("push")
    s.add_argument("--dir", required=True)
    s.add_argument("--kind", required=True, choices=PUSH_KINDS)
    s.add_argument("file")
    s = sub.add_parser("counts")
    s.add_argument("--labels", required=True)
    s = sub.add_parser("selftest")
    s.add_argument("--dir", required=True)
    return p


def main(argv=None):
    """Run the CLI.

    Args:
        argv: Argument list. None uses ``sys.argv``.

    Returns:
        Exit code 0 on success. Errors print one line to stderr and exit non-zero.
    """
    a = build_parser().parse_args(argv)
    try:
        {"inspect": cmd_inspect, "prepare": cmd_prepare, "serve": cmd_serve, "stop": cmd_stop,
         "push": cmd_push, "counts": cmd_counts, "selftest": cmd_selftest}[a.cmd](a)  # fmt: skip
    except (SchemaError, ConfigError, OSError) as exc:
        die(str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
