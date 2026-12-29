"""Tests for watch_annotations.py: change detection, state file, retry, and exit codes."""

import hashlib
import json
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "error-discovery" / "scripts"
SCRIPT = SCRIPTS / "watch_annotations.py"
sys.path.insert(0, str(SCRIPTS))

import watch_annotations  # noqa: E402

POLL = 0.05  # poll interval for subprocess tests, seconds
WAIT = 8.0  # longest wait for an expected event or state file
QUIET = 0.5  # how long "prints nothing" must hold (10 polls)


def ann(id_, trace="t1", note="note"):
    return {
        "id": id_,
        "trace_id": trace,
        "step": 0,
        "quote": "q",
        "occurrence": 0,
        "note": note,
        "created": "2026-01-01T00:00:00Z",
    }


def write_ann(d, *items):
    (Path(d) / "annotations.json").write_text(json.dumps({"annotations": list(items)}))


def label_line(trace, fm="fm-a", label="Fail", note=""):
    return json.dumps(
        {
            "trace_id": trace,
            "failure_mode": fm,
            "label": label,
            "borderline": False,
            "source": "random",
            "note": note,
            "labeler": "me",
            "ts": "2026-01-01T00:00:00Z",
        }
    )


def append_label(path, *lines):
    with open(path, "a") as f:
        for line in lines:
            f.write(line + "\n")


class Proc:
    """A running watch process with a reader thread that queues stdout lines."""

    def __init__(self, d, *extra, interval=POLL):
        self.dir = Path(d)
        self.p = subprocess.Popen(
            [sys.executable, str(SCRIPT), "--dir", str(d), "--interval", str(interval), *extra],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.q = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.q.put(line)

    def ready(self):
        """Wait for the first poll, which always writes the state file."""
        deadline = time.monotonic() + WAIT
        state = self.dir / "watch-state.json"
        while time.monotonic() < deadline:
            if state.exists():
                return self
            time.sleep(0.02)
        raise AssertionError("state file never appeared")

    def events(self, n=1):
        out = []
        for _ in range(n):
            out.append(json.loads(self.q.get(timeout=WAIT)))
        return out

    def quiet(self):
        time.sleep(QUIET)
        assert self.q.empty(), self.q.get()

    def stop(self, sig=signal.SIGTERM):
        self.p.send_signal(sig)
        code = self.p.wait(timeout=WAIT)
        self.p.stdout.close()
        self.p.stderr.close()
        return code


@pytest.fixture
def d(tmp_path):
    session = tmp_path / "session"
    session.mkdir()
    return session


@pytest.fixture
def procs():
    started = []
    yield started
    for p in started:
        if p.p.poll() is None:
            p.p.kill()
            p.p.wait()


def start(procs, *args, **kwargs):
    p = Proc(*args, **kwargs)
    procs.append(p)
    return p


# --- first start and state --------------------------------------------------


def test_first_start_with_no_state_is_silent(d, procs):
    write_ann(d, ann("a1"))
    p = start(procs, d).ready()
    p.quiet()
    assert p.stop() == 0


def test_emit_existing_prints_existing_annotations(d, procs):
    write_ann(d, ann("a1", note="hello"), ann("a2"))
    p = start(procs, d, "--emit-existing")
    events = p.events(2)
    assert {e["id"] for e in events} == {"a1", "a2"}
    assert all(e["event"] == "added" and e["kind"] == "annotation" for e in events)
    assert events[0]["trace_id"] == "t1" and events[0]["note"] == "hello"
    p.stop()


def test_state_file_holds_id_to_sha256(d, procs):
    item = ann("a1")
    write_ann(d, item)
    p = start(procs, d).ready()
    p.stop()
    state = json.loads((d / "watch-state.json").read_text())
    sha = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
    assert state["annotations"] == {"a1": sha}


def test_annotation_written_while_stopped_is_reported_on_next_start(d, procs):
    write_ann(d, ann("a1"))
    first = start(procs, d).ready()
    first.stop()
    write_ann(d, ann("a1"), ann("a2", note="while stopped"))
    second = start(procs, d)
    (event,) = second.events(1)
    assert event["event"] == "added" and event["id"] == "a2"
    second.quiet()
    second.stop()


def test_label_written_while_stopped_is_reported_on_next_start(d, procs, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    append_label(labels, label_line("t1"))
    first = start(procs, d, "--labels", str(labels)).ready()
    first.stop()
    append_label(labels, label_line("t2", label="Pass"))
    second = start(procs, d, "--labels", str(labels))
    (event,) = second.events(1)
    assert event["kind"] == "label" and event["event"] == "added" and event["trace_id"] == "t2"
    second.stop()


# --- annotations ------------------------------------------------------------


def test_add_change_delete_annotation(d, procs):
    p = start(procs, d).ready()
    write_ann(d, ann("a1", note="first"))
    (added,) = p.events(1)
    assert added == {
        "event": "added",
        "kind": "annotation",
        "id": "a1",
        "trace_id": "t1",
        "note": "first",
    }
    write_ann(d, ann("a1", note="edited"))
    (changed,) = p.events(1)
    assert changed["event"] == "changed" and changed["note"] == "edited"
    write_ann(d)
    (deleted,) = p.events(1)
    assert deleted["event"] == "deleted" and deleted["id"] == "a1"
    assert deleted["trace_id"] == "t1"  # remembered from this run
    p.quiet()
    assert p.stop() == 0


def test_note_is_cut_to_200_chars(d, procs):
    p = start(procs, d).ready()
    write_ann(d, ann("a1", note="x" * 500))
    (event,) = p.events(1)
    assert event["note"] == "x" * watch_annotations.NOTE_CHARS == "x" * 200
    p.stop()


def test_no_change_prints_nothing(d, procs):
    write_ann(d, ann("a1"))
    p = start(procs, d).ready()
    p.quiet()
    p.stop()


def test_truncated_json_prints_nothing_and_recovers(d, procs):
    p = start(procs, d).ready()
    (d / "annotations.json").write_text('{"annotations": [{"id": "a1", "trace_id": "t1"')
    p.quiet()
    write_ann(d, ann("a1"))
    (event,) = p.events(1)
    assert event["event"] == "added" and event["id"] == "a1"
    p.stop()


def test_truncated_json_with_stable_stat_is_retried_until_fixed(d, procs):
    # Same mtime and size cannot be forced, but a broken file must not be marked as seen.
    w = watch_annotations.Watcher(d)
    w.tick()
    (d / "annotations.json").write_text("{not json")
    assert w.tick() == []
    write_ann(d, ann("a1"))
    assert [e["event"] for e in w.tick()] == ["added"]


# --- labels -----------------------------------------------------------------


def test_without_labels_flag_label_lines_produce_no_event(d, procs, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    p = start(procs, d).ready()
    append_label(labels, label_line("t1"))
    p.quiet()
    p.stop()


def test_labels_print_one_event_per_new_line(d, procs, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    p = start(procs, d, "--labels", str(labels)).ready()
    append_label(labels, label_line("t1"), label_line("t2", label="Pass", note="n" * 300))
    events = p.events(2)
    assert [e["trace_id"] for e in events] == ["t1", "t2"]
    assert all(e["kind"] == "label" and e["event"] == "added" for e in events)
    assert events[1]["label"] == "Pass" and events[1]["failure_mode"] == "fm-a"
    assert events[1]["note"] == "n" * 200
    p.quiet()
    p.stop()


def test_changed_label_for_same_trace_prints_changed(d, procs, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    p = start(procs, d, "--labels", str(labels)).ready()
    append_label(labels, label_line("t1", label="Fail"))
    assert p.events(1)[0]["event"] == "added"
    append_label(labels, label_line("t1", label="Pass"))
    (event,) = p.events(1)
    assert event["event"] == "changed" and event["label"] == "Pass"
    p.stop()


def test_labels_first_start_is_silent(d, procs, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    append_label(labels, label_line("t1"), label_line("t2"))
    p = start(procs, d, "--labels", str(labels)).ready()
    p.quiet()
    p.stop()


def test_partial_label_line_is_retried_not_printed(d, procs, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    p = start(procs, d, "--labels", str(labels)).ready()
    full = label_line("t1")
    with open(labels, "a") as f:
        f.write(full[:20])
    p.quiet()
    with open(labels, "a") as f:
        f.write(full[20:] + "\n")
    (event,) = p.events(1)
    assert event["trace_id"] == "t1"
    p.quiet()
    p.stop()


def test_label_state_records_line_count_and_map(d, procs, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    p = start(procs, d, "--labels", str(labels)).ready()
    append_label(labels, label_line("t1"), label_line("t1", label="Pass"))
    p.events(2)
    p.quiet()
    p.stop()
    state = json.loads((d / "watch-state.json").read_text())
    entry = state["labels"][str(labels.resolve())]
    assert entry["lines"] == 2
    assert list(entry["map"].values()) == ["Pass"]


# --- polling behavior -------------------------------------------------------


def test_reads_happen_only_after_stat_changes(d, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    write_ann(d, ann("a1"))
    append_label(labels, label_line("t1"))
    w = watch_annotations.Watcher(d, labels=labels)
    w.tick()
    base = w.reads
    assert base == 2  # one annotations read, one labels read
    for _ in range(20):
        assert w.tick() == []
    assert w.reads == base  # unchanged files are never re-read
    write_ann(d, ann("a1"), ann("a2"))
    assert len(w.tick()) == 1
    assert w.reads == base + 1


# --- exit codes -------------------------------------------------------------


def test_sigterm_exits_zero(d, procs):
    p = start(procs, d).ready()
    assert p.stop(signal.SIGTERM) == 0


def test_sigint_exits_zero(d, procs):
    p = start(procs, d).ready()
    assert p.stop(signal.SIGINT) == 0


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=WAIT
    )


def test_missing_dir_exits_one_with_one_stderr_line(tmp_path):
    r = run_cli("--dir", str(tmp_path / "nope"))
    assert r.returncode == 1
    assert r.stdout == ""
    assert len(r.stderr.strip().splitlines()) == 1


def test_dir_vanishing_exits_one(d, procs):
    p = start(procs, d).ready()
    shutil.rmtree(d)
    assert p.p.wait(timeout=WAIT) == 1
    p.p.stdout.close()
    p.p.stderr.close()


def test_usage_errors_exit_two(d):
    assert run_cli().returncode == 2
    assert run_cli("--dir", str(d), "--interval", "0").returncode == 2
    assert run_cli("--dir", str(d), "--bogus").returncode == 2


def test_shrunk_labels_file_is_replayed_and_only_differences_reported(d, tmp_path):
    labels = tmp_path / "fm-a.jsonl"
    append_label(labels, label_line("t1"), label_line("t2"), label_line("t3"))
    w = watch_annotations.Watcher(d, labels=labels, emit_existing=True)
    assert len(w.tick()) == 3
    w.commit()
    labels.write_text(label_line("t1") + "\n" + label_line("t2", label="Pass") + "\n")
    events = w.tick()
    assert [(e["trace_id"], e["event"], e["label"]) for e in events] == [("t2", "changed", "Pass")]
