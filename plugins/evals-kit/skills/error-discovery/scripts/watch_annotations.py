#!/usr/bin/env python3
"""Watch review-app annotations and labels. Print one JSON line per change.

Run it through the Claude Code Monitor tool. Each stdout line becomes a notification, so
nothing else prints. Errors go to stderr as one line.

Usage:
    watch_annotations.py --dir DIR [--labels PATH] [--interval 2] [--emit-existing]

Watches ``DIR/annotations.json`` and, with ``--labels``, a ``labels/<fm>.jsonl`` file. It
polls ``os.stat`` (mtime and size) every ``--interval`` seconds and parses a file only after
that pair changes. State lives in ``DIR/watch-state.json`` so changes made while the watcher
was stopped are reported on the next start.

Event line:
    {"event": "added|changed|deleted", "kind": "annotation|label", "id", "trace_id", "note"}
Label events also carry ``failure_mode`` and ``label``.

Exit codes:
    0  SIGTERM or SIGINT
    1  DIR is missing or vanished
    2  usage error
"""

import argparse
import hashlib
import json
import os
import signal
import sys
import threading

# Annotation and label notes are cut to this many characters in an event.
NOTE_CHARS = 200

# Default seconds between stat polls (upstream value).
DEFAULT_INTERVAL = 2.0

STATE_NAME = "watch-state.json"
ANNOTATIONS_NAME = "annotations.json"


def _stat_key(path: str):
    """Return ``(mtime_ns, size)`` for ``path``, or None when it does not exist."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _sha(obj) -> str:
    """Return the SHA-256 hex digest of a JSON-serializable object, key order ignored."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _event(event: str, kind: str, id_, trace_id, note, **extra) -> dict:
    """Build one event dict."""
    out = {
        "event": event,
        "kind": kind,
        "id": id_,
        "trace_id": trace_id,
        "note": str(note or "")[:NOTE_CHARS],
    }
    out.update(extra)
    return out


class Watcher:
    """Poll annotation and label files and report changes against saved state.

    Attributes:
        reads: Number of times a watched file was opened and read. Tests use it to check
            that unchanged files are never re-read.
    """

    def __init__(self, dir_path, labels=None, emit_existing: bool = False):
        """Load saved state.

        Args:
            dir_path: Session directory that holds ``annotations.json`` and the state file.
            labels: Optional path to a labels JSONL file.
            emit_existing: Report what is already on disk when no state exists for a file.
        """
        self.dir = str(dir_path)
        self.ann_path = os.path.join(self.dir, ANNOTATIONS_NAME)
        self.state_path = os.path.join(self.dir, STATE_NAME)
        self.labels_path = os.path.realpath(labels) if labels else None
        self.emit_existing = emit_existing
        self.reads = 0
        self.dirty = True  # the first poll always writes the state file
        self._ann_stat = None
        self._lab_stat = None
        self._ann_seen: dict = {}  # id -> annotation, for the trace id of deleted events
        self.state = self._load()
        # None means "no baseline yet": the first read becomes the baseline silently.
        if "annotations" not in self.state:
            self.state["annotations"] = {} if emit_existing else None
        self.state.setdefault("labels", {})
        if self.labels_path and self.labels_path not in self.state["labels"]:
            self.state["labels"][self.labels_path] = (
                {"lines": 0, "map": {}} if emit_existing else None
            )

    def _load(self) -> dict:
        """Return the saved state, or an empty dict when it is missing or unreadable."""
        try:
            with open(self.state_path, encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            return {}
        return state if isinstance(state, dict) else {}

    def commit(self) -> None:
        """Write the state file atomically when it changed."""
        if not self.dirty:
            return
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f)
        os.replace(tmp, self.state_path)
        self.dirty = False

    def tick(self) -> list[dict]:
        """Poll once.

        Returns:
            Events found, in order. Call ``commit`` after reporting them.
        """
        events: list[dict] = []
        self._poll_annotations(events)
        if self.labels_path:
            self._poll_labels(events)
        return events

    def _read(self, path: str):
        """Read a file as text and count the read. Returns None on an OS error."""
        self.reads += 1
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return None

    def _poll_annotations(self, events: list) -> None:
        key = _stat_key(self.ann_path)
        if key is None and self.state["annotations"] is None:
            self.state["annotations"] = {}  # nothing on disk yet: silent empty baseline
            self.dirty = True
        if key is None or key == self._ann_stat:
            return
        text = self._read(self.ann_path)
        try:
            items = json.loads(text)["annotations"]
            current = {a["id"]: a for a in items if isinstance(a, dict) and "id" in a}
        except (TypeError, ValueError, KeyError):
            return  # partial write: retry on the next tick, stat stays unseen
        self._ann_stat = key
        hashes = {i: _sha(a) for i, a in current.items()}
        old = self.state["annotations"]
        if old is not None:  # None: first ever read, silent baseline
            for i, a in current.items():
                if i not in old:
                    events.append(
                        _event("added", "annotation", i, a.get("trace_id"), a.get("note"))
                    )
                elif old[i] != hashes[i]:
                    events.append(
                        _event("changed", "annotation", i, a.get("trace_id"), a.get("note"))
                    )
            for i in old:
                if i not in current:
                    seen = self._ann_seen.get(i, {})
                    events.append(
                        _event("deleted", "annotation", i, seen.get("trace_id"), seen.get("note"))
                    )
        self._ann_seen.update(current)
        if old != hashes:
            self.state["annotations"] = hashes
            self.dirty = True
        elif old is None:
            self.dirty = True

    def _poll_labels(self, events: list) -> None:
        entry = self.state["labels"][self.labels_path]
        key = _stat_key(self.labels_path)
        if key is None and entry is None:
            self.state["labels"][self.labels_path] = {"lines": 0, "map": {}}
            self.dirty = True
        if key is None or key == self._lab_stat:
            return
        text = self._read(self.labels_path)
        if text is None:
            return
        lines = text.split("\n")
        partial = lines.pop()  # text after the last newline: complete only if it parses
        if partial.strip():
            try:
                json.loads(partial)
                lines.append(partial)
            except ValueError:
                pass  # a write is in progress: retry on the next tick
        self._lab_stat = key
        silent = entry is None
        start = 0 if silent else entry["lines"]
        labels = {} if silent else dict(entry["map"])
        rewrite = start > len(lines)  # the file shrank: replay it and report only differences
        if rewrite:
            start, labels = 0, dict(entry["map"])
        for raw in lines[start:]:
            try:
                row = json.loads(raw)
                trace, fm, label = row["trace_id"], row["failure_mode"], row["label"]
            except (ValueError, KeyError, TypeError):
                continue  # a bad complete line is skipped for good
            slot = json.dumps([trace, fm])
            if not silent:
                kind = "added" if slot not in labels else "changed"
                if not (rewrite and labels.get(slot) == label):
                    events.append(
                        _event(
                            kind,
                            "label",
                            f"{trace}:{fm}",
                            trace,
                            row.get("note"),
                            failure_mode=fm,
                            label=label,
                        )
                    )
            labels[slot] = label
        new = {"lines": len(lines), "map": labels}
        if new != entry:
            self.state["labels"][self.labels_path] = new
            self.dirty = True


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Print one JSON line per annotation or label change.")
    p.add_argument("--dir", required=True, help="session directory with annotations.json")
    p.add_argument("--labels", help="labels JSONL file to watch (adds label events)")
    p.add_argument("--interval", type=float, default=DEFAULT_INTERVAL, help="seconds between polls")
    p.add_argument("--emit-existing", action="store_true", help="report what is already on disk")
    return p


def main(argv=None) -> int:
    """Run the watch loop.

    Args:
        argv: Argument list. Defaults to ``sys.argv[1:]``.

    Returns:
        Exit code: 0 on SIGTERM or SIGINT, 1 when ``--dir`` is missing or vanishes, 2 on a
        usage error (argparse exits with 2 itself).
    """
    parser = _parser()
    args = parser.parse_args(argv)
    if args.interval <= 0:
        parser.error("--interval must be greater than 0")
    if not os.path.isdir(args.dir):
        print(f"watch_annotations: directory not found: {args.dir}", file=sys.stderr)
        return 1
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    watcher = Watcher(args.dir, labels=args.labels, emit_existing=args.emit_existing)
    try:
        while True:
            if not os.path.isdir(args.dir):
                print(f"watch_annotations: directory vanished: {args.dir}", file=sys.stderr)
                return 1
            try:
                for event in watcher.tick():
                    print(json.dumps(event, ensure_ascii=False), flush=True)
                watcher.commit()
            except OSError:
                if not os.path.isdir(args.dir):
                    print(f"watch_annotations: directory vanished: {args.dir}", file=sys.stderr)
                    return 1
                raise
            if stop.wait(args.interval):
                return 0
    except BrokenPipeError:
        return 0  # the reader closed stdout: stop quietly


if __name__ == "__main__":
    sys.exit(main())
