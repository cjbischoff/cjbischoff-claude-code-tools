"""Tests for review_server.py: guards, endpoints, labeling, CLI, assets.

Servers bind 127.0.0.1 with port 0. Nothing touches the network.
"""

import http.client
import json
import os
import re
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "skills" / "error-discovery" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
TRACES = FIXTURES / "server_traces.jsonl"
RECORDS = FIXTURES / "server_records.jsonl"
CONFIG = FIXTURES / "server_config.json"
SCRIPT = SCRIPTS / "review_server.py"
sys.path.insert(0, str(SCRIPTS))

import review_server as rs  # noqa: E402

ALLOWED_NODES = {"p", "h", "ul", "ol", "li", "pre", "blockquote", "text", "code", "strong",
                 "em", "a", "mark"}  # fmt: skip


class Client:
    """Minimal HTTP client that can forge Host, Origin, and token headers."""

    def __init__(self, server):
        self.port = server.server_address[1]
        self.token = server.app.token

    def req(self, method, path, body=None, *, token="auto", host="auto", origin=None,
            ctype="application/json", raw=None):  # fmt: skip
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        conn.putheader("Host", f"127.0.0.1:{self.port}" if host == "auto" else host)
        if token == "auto":
            token = self.token if method == "POST" else None
        if token:
            conn.putheader("X-Evals-Token", token)
        if origin:
            conn.putheader("Origin", origin)
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None:
            conn.putheader("Content-Type", ctype)
            conn.putheader("Content-Length", str(len(data)))
        conn.endheaders(data)
        resp = conn.getresponse()
        payload = resp.read()
        conn.close()
        try:
            parsed = json.loads(payload)
        except ValueError:
            parsed = payload
        return resp.status, resp.headers, parsed

    def get(self, path, **kw):
        return self.req("GET", path, **kw)

    def post(self, path, body, **kw):
        return self.req("POST", path, body, **kw)


@pytest.fixture
def session_dir(tmp_path):
    return tmp_path / "evals" / "taxonomy" / "session"


@pytest.fixture
def start(session_dir):
    """Factory: start a server in a thread. Returns (server, client)."""
    started = []

    def _start(traces=TRACES, **kw):
        server = rs.make_server(traces, session_dir, **kw)
        thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        thread.start()
        started.append(server)
        return server, Client(server)

    yield _start
    for server in started:
        server.shutdown()
        server.server_close()
        server.cleanup()


@pytest.fixture
def srv(start):
    return start()


def ann(aid="a1", tid="t2", step=1, quote="Refunds", occurrence=0, note="n"):
    return {"id": aid, "trace_id": tid, "step": step, "quote": quote, "occurrence": occurrence,
            "note": note, "created": "2026-11-01T00:00:00Z"}  # fmt: skip


def sug(sid="s1", tid="t1", state="pending"):
    return {"id": sid, "trace_id": tid, "step": 0, "quote": "table", "occurrence": 0,
            "failure_mode_id": "bad-booking", "reason": "r", "state": state}  # fmt: skip


def walk(tree):
    for node in tree:
        yield node
        if isinstance(node.get("c"), list):
            yield from walk(node["c"])


# ---- binding and CLI ---------------------------------------------------------------------


def test_binds_loopback_only(srv):
    server, _ = srv
    assert server.socket.getsockname()[0] == "127.0.0.1"


def test_no_host_flag():
    with pytest.raises(SystemExit) as exc:
        rs.main(["serve", "--traces", "x", "--dir", "y", "--host", "0.0.0.0"])
    assert exc.value.code == 2


def test_server_json_token_and_gitignore(srv, session_dir):
    server, _ = srv
    info = json.loads((session_dir / "server.json").read_text())
    assert info["port"] == server.server_address[1]
    assert info["url"] == f"http://127.0.0.1:{info['port']}/"
    assert info["pid"] == os.getpid()
    token = session_dir / "token"
    assert token.read_text() == server.app.token
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    ignore = (session_dir.parent.parent / ".gitignore").read_text().splitlines()
    assert "taxonomy/session/token" in ignore
    assert "taxonomy/session/server.json" in ignore


# ---- guards ------------------------------------------------------------------------------


def test_post_without_or_wrong_token_is_403(srv):
    _, c = srv
    assert c.post("/api/reviewed", {"reviewed": []}, token=None)[0] == 403
    assert c.post("/api/reviewed", {"reviewed": []}, token="nope")[0] == 403


def test_cross_origin_is_403(srv):
    _, c = srv
    assert c.post("/api/reviewed", {"reviewed": []}, origin="http://evil.example")[0] == 403
    ok = c.post("/api/reviewed", {"reviewed": []}, origin=f"http://127.0.0.1:{c.port}")
    assert ok[0] == 200


def test_absent_origin_with_token_is_allowed(srv):
    _, c = srv
    assert c.post("/api/reviewed", {"reviewed": ["t1"]})[0] == 200


def test_foreign_host_is_403_on_get_and_post(srv):
    _, c = srv
    evil = f"evil.example:{c.port}"
    for path in ("/", "/api/session", "/assets/app.js", "/api/config"):
        assert c.get(path, host=evil)[0] == 403, path
    assert c.post("/api/reviewed", {"reviewed": []}, host=evil)[0] == 403
    assert c.get("/api/session", host=f"127.0.0.1:{c.port + 1}")[0] == 403


def test_localhost_host_is_accepted(srv):
    _, c = srv
    assert c.get("/api/session", host=f"localhost:{c.port}")[0] == 200


def test_content_type_415(srv):
    _, c = srv
    assert c.req("POST", "/api/reviewed", raw=b"{}", ctype="text/plain")[0] == 415


def test_body_over_max_is_413(srv):
    _, c = srv
    big = b'{"reviewed": []}' + b" " * rs.MAX_BODY
    assert c.req("POST", "/api/reviewed", raw=big)[0] == 413


def test_unknown_key_and_bad_type_are_400(srv):
    _, c = srv
    assert c.post("/api/reviewed", {"reviewed": [], "extra": 1})[0] == 400
    assert c.post("/api/reviewed", {"reviewed": [1]})[0] == 400
    assert c.req("POST", "/api/reviewed", raw=b"{not json")[0] == 400
    assert c.post("/api/reviewed", {"reviewed": ["no-such-trace"]})[0] == 400
    bad = ann(step=-2)
    assert c.post("/api/annotations", {"annotations": [bad]})[0] == 400
    assert c.post("/api/annotations", {"annotations": [ann(), ann()]})[0] == 400


def test_csp_on_every_response(srv):
    _, c = srv
    results = [
        c.get("/"), c.get("/assets/app.js"), c.get("/api/session"), c.get("/nope"),
        c.get("/", host="evil.example"), c.post("/api/session", {}), c.get("/api/graph"),
        c.post("/api/reviewed", {"reviewed": []}, token=None), c.req("PUT", "/api/reviewed"),
    ]  # fmt: skip
    for status, headers, _ in results:
        csp = headers["Content-Security-Policy"]
        assert "default-src 'none'" in csp and "script-src 'self'" in csp, status
        assert "frame-ancestors 'none'" in csp
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Cache-Control"] == "no-store"


def test_method_not_allowed(srv):
    _, c = srv
    assert c.post("/api/session", {})[0] == 405
    assert c.req("POST", "/api/traces/t1", raw=b"{}")[0] == 405


# ---- assets ------------------------------------------------------------------------------


def test_asset_allowlist_and_traversal(srv):
    _, c = srv
    status, headers, _ = c.get("/")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    assert c.get("/assets/app.js")[1]["Content-Type"].startswith("text/javascript")
    assert c.get("/assets/app.css")[0] == 200
    for bad in ("/assets/..%2f", "/assets/..%2fserver.json", "/assets/../review_server.py",
                "/assets/app.js/", "/assets/", "/assets/server.json"):  # fmt: skip
        assert c.get(bad)[0] == 404, bad


def test_assets_have_no_unsafe_sinks_or_urls():
    banned = ("innerHTML", "insertAdjacentHTML", "document.write", "eval(")
    for name in ("index.html", "app.css", "app.js"):
        text = (SCRIPTS / "assets" / name).read_text(encoding="utf-8")
        for word in banned:
            assert word not in text, f"{name} contains {word}"
        urls = [u for u in re.findall(r"https?://[^\s\"'`)<>]+", text)]
        assert set(urls) <= {"http://www.w3.org/2000/svg"}, f"{name}: {urls}"
    html = (SCRIPTS / "assets" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.IGNORECASE), "inline script"
    assert " style=" not in html and "onclick" not in html


# ---- persistence -------------------------------------------------------------------------


def test_post_persists_and_survives_restart(start):
    server, c = start()
    assert c.post("/api/reviewed", {"reviewed": ["t1", "t1", "t2"]})[0] == 200
    assert c.post("/api/annotations", {"annotations": [ann()]})[0] == 200
    server.shutdown()
    server.server_close()
    server.cleanup()
    _, c2 = start()
    assert c2.get("/api/reviewed")[2] == {"reviewed": ["t1", "t2"]}
    assert c2.get("/api/annotations")[2]["annotations"][0]["id"] == "a1"


def test_atomic_write_keeps_old_file_when_interrupted(tmp_path, monkeypatch):
    target = tmp_path / "doc.json"
    target.write_text("old")

    def boom(*_):
        raise OSError("interrupted")

    monkeypatch.setattr(rs.os, "replace", boom)
    with pytest.raises(OSError):
        rs.atomic_write(target, "new")
    assert target.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["doc.json"]


def test_defaults_for_missing_documents(srv):
    _, c = srv
    assert c.get("/api/annotations")[2] == {"annotations": []}
    assert c.get("/api/reviewed")[2] == {"reviewed": []}
    assert c.get("/api/patterns")[2] == {"failure_modes": []}
    assert c.get("/api/samples")[2] == {"samples": [], "total": 6}
    assert c.get("/api/graph")[0] == 404


def test_samples_and_patterns_roundtrip(srv):
    _, c = srv
    samples = {"samples": [{"trace_id": "t2", "reason": "cluster", "cluster": 1}]}
    assert c.post("/api/samples", samples)[0] == 200
    assert c.get("/api/samples")[2]["samples"] == samples["samples"]
    assert c.post("/api/samples", {"samples": [{"trace_id": "zz", "reason": "random"}]})[0] == 400
    pat = {"failure_modes": [{"id": "x", "name": "X", "definition": "d",
                              "examples": [{"trace_id": "t1", "quote": "q"}], "count": 1}]}  # fmt: skip
    assert c.post("/api/patterns", pat)[0] == 200
    assert c.get("/api/patterns")[2] == pat


# ---- suggestions and reviewed ------------------------------------------------------------


def test_suggestions_withheld_until_trace_reviewed(srv):
    _, c = srv
    assert c.post("/api/suggestions", {"suggestions": [sug()]})[0] == 200
    assert c.get("/api/suggestions")[2] == {"suggestions": []}
    assert c.get("/api/traces/t1")[2]["suggestions"] == []
    c.post("/api/reviewed", {"reviewed": ["t1"]})
    assert [s["id"] for s in c.get("/api/suggestions")[2]["suggestions"]] == ["s1"]
    trace = c.get("/api/traces/t1")[2]
    assert [s["id"] for s in trace["suggestions"]] == ["s1"]
    ids = {n["id"] for step in trace["steps"] for n in walk(step["blocks"]) if n["t"] == "mark"}
    assert ids == {"s1"}


def test_suggestions_merge_by_id(srv):
    _, c = srv
    c.post("/api/suggestions", {"suggestions": [sug("s1")]})
    out = c.post(
        "/api/suggestions", {"suggestions": [sug("s2", "t2"), sug("s1", state="accepted")]}
    )
    assert out[2]["count"] == 2
    c.post("/api/reviewed", {"reviewed": ["t1", "t2"]})
    states = {s["id"]: s["state"] for s in c.get("/api/suggestions")[2]["suggestions"]}
    assert states == {"s1": "accepted", "s2": "pending"}


# ---- trace view --------------------------------------------------------------------------


def test_trace_view_steps_and_unknown_id(srv):
    _, c = srv
    t1 = c.get("/api/traces/t1")[2]
    assert [s["type"] for s in t1["steps"]] == ["message"] * 2 + [
        "tool_call",
        "tool_result",
        "message",
    ]
    assert t1["steps"][2]["blocks"][0]["t"] == "pre"  # tool text is shown verbatim
    t2 = c.get("/api/traces/t2")[2]  # no steps: input then output
    assert [s["role"] for s in t2["steps"]] == ["user", "assistant"]
    t3 = c.get("/api/traces/t3")[2]
    assert t3["steps"][0]["blocks"][0]["t"] == "pre"  # non-string input is a JSON block
    assert c.get("/api/traces/nope")[0] == 404
    assert c.get("/api/traces/t%2F1")[0] == 404


def test_trace_output_is_allowlisted_tree(srv):
    _, c = srv
    t3 = c.get("/api/traces/t3")[2]
    nodes = list(walk(t3["steps"][1]["blocks"]))
    assert {n["t"] for n in nodes} <= ALLOWED_NODES
    flat = json.dumps(t3)
    assert '"t": "script"' not in flat and '"t": "img"' not in flat
    assert all(not n.get("href", "").startswith("javascript") for n in nodes)
    raw = "".join(n["c"] for n in nodes if n["t"] == "text")
    assert "<script>alert(1)</script>" in raw  # kept as text, never markup


def test_annotation_highlight_and_anchoring(srv):
    _, c = srv
    good = ann("a1", quote="Refunds", occurrence=1)
    stale = ann("a2", quote="gone away", occurrence=0)
    trace_note = ann("a3", step=-1, quote="")
    c.post("/api/annotations", {"annotations": [good, stale, trace_note]})
    view = c.get("/api/traces/t2")[2]
    marks = [n for n in walk(view["steps"][1]["blocks"]) if n["t"] == "mark"]
    assert [m["id"] for m in marks] == ["a1"]
    anchored = {a["id"]: a["anchored"] for a in view["annotations"]}
    assert anchored == {"a1": True, "a2": False, "a3": True}


# ---- labeling ----------------------------------------------------------------------------


def label(tid, lab="Pass", **kw):
    return {"trace_id": tid, "label": lab, **kw}


@pytest.fixture
def labeling(start, tmp_path):
    path = tmp_path / "evals" / "labels" / "fm-one.jsonl"
    server, c = start(labeling=True, failure_mode="fm-one", labels=path)
    return server, c, path


def test_labeling_post_appends_one_line(labeling):
    _, c, path = labeling
    status, _, body = c.post("/api/labels", label("t1", "Fail", borderline=True, note="hm"))
    assert status == 200
    lines = path.read_text().splitlines()
    assert len(lines) == 1
    line = json.loads(lines[0])
    assert line["failure_mode"] == "fm-one" and line["label"] == "Fail" and line["borderline"]
    assert line["source"] == "random"  # no samples pushed: seeded shuffle, labeled random
    assert line["labeler"] == "human" and line["ts"].endswith("Z")
    c.post("/api/labels", label("t2"))
    assert len(path.read_text().splitlines()) == 2


def test_labeling_last_wins_and_defer_excluded(labeling):
    _, c, path = labeling
    c.post("/api/samples", {"samples": [{"trace_id": "t1", "reason": "suggestion"},
                                        {"trace_id": "t2", "reason": "cluster"},
                                        {"trace_id": "t3", "reason": "random"}]})  # fmt: skip
    c.post("/api/labels", label("t1", "Pass"))
    c.post("/api/labels", label("t1", "Fail"))
    c.post("/api/labels", label("t2", "Pass"))
    c.post("/api/labels", label("t3", "Defer"))
    c.post("/api/labels", label("t5", "Fail"))  # not in samples: not test-eligible
    got = c.get("/api/labels")[2]
    counts = got["counts"]
    assert got["labels"]["t1"]["label"] == "Fail" and len(path.read_text().splitlines())
    assert (counts["Pass"], counts["Fail"], counts["Defer"]) == (1, 2, 1)
    assert counts["by_source"]["suggestion"] == {"Pass": 0, "Fail": 1}
    assert counts["by_source"]["breadth"]["Fail"] == 1
    assert counts["by_source"]["random"] == {"Pass": 0, "Fail": 0}  # Defer not counted
    assert counts["test_eligible"] == {"Pass": 1, "Fail": 0}
    assert counts["unlabeled"] == 0  # all three samples carry a label


def test_labeling_rejects_bad_input(labeling):
    _, c, _ = labeling
    assert c.post("/api/labels", label("t1", "Maybe"))[0] == 400
    assert c.post("/api/labels", label("zz"))[0] == 400
    assert c.post("/api/labels", {"trace_id": "t1", "label": "Pass", "source": "random"})[0] == 400


def test_labels_endpoint_only_in_labeling_mode(srv):
    _, c = srv
    assert c.get("/api/labels")[0] == 404
    assert c.post("/api/labels", label("t1"))[0] == 404
    assert c.get("/api/config")[2]["labeling"] is False


def test_labeling_options_validated(session_dir, tmp_path):
    with pytest.raises(rs.ConfigError):
        rs.make_server(TRACES, session_dir, labeling=True)
    with pytest.raises(rs.ConfigError):
        rs.make_server(TRACES, session_dir, labels=tmp_path / "x.jsonl")
    with pytest.raises(rs.ConfigError):
        rs.make_server(TRACES, session_dir, labeling=True, failure_mode="Bad Id",
                       labels=tmp_path / "x.jsonl")  # fmt: skip


def test_corrupt_labels_file_stops_startup(session_dir, tmp_path):
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"trace_id": "t1"}\n')
    with pytest.raises(rs.SchemaError):
        rs.make_server(TRACES, session_dir, labeling=True, failure_mode="fm", labels=bad)


# ---- custom layout -----------------------------------------------------------------------


def test_custom_layout(start, tmp_path):
    path = tmp_path / "labels.jsonl"
    _, c = start(RECORDS, labeling=True, failure_mode="fm-one", labels=path, config=CONFIG)
    cfg = c.get("/api/config")[2]
    assert cfg["layout"] == "custom" and cfg["id_field"] == "case_id"
    assert [f["label"] for f in cfg["fields"]] == ["Query", "Answer", "Raw input"]
    view = c.get("/api/traces/c1")[2]
    assert view["layout"] == "custom"
    assert view["fields"][0]["blocks"][0]["c"][0]["c"] == "Reset my password"
    assert any(n["t"] == "strong" for n in walk(view["fields"][1]["blocks"]))
    assert view["fields"][2]["blocks"][0]["t"] == "pre"
    assert c.post("/api/labels", label("c2", "Fail"))[0] == 200
    assert json.loads(path.read_text().splitlines()[0])["trace_id"] == "c2"


def test_custom_config_with_unresolved_path_is_rejected(session_dir, tmp_path):
    cfg = json.loads(CONFIG.read_text())
    cfg["fields"].append({"path": "input.nothing", "label": "X", "display": "text"})
    bad = tmp_path / "bad.config.json"
    bad.write_text(json.dumps(cfg))
    with pytest.raises(rs.ConfigError, match="resolves in no record"):
        rs.make_server(RECORDS, session_dir, labeling=True, failure_mode="fm",
                       labels=tmp_path / "l.jsonl", config=bad)  # fmt: skip
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "serve", "--traces", str(RECORDS), "--dir", str(session_dir),
         "--labeling", "--failure-mode", "fm", "--labels", str(tmp_path / "l.jsonl"),
         "--config", str(bad)], capture_output=True, text=True, timeout=30)  # fmt: skip
    assert proc.returncode == 1 and "resolves in no record" in proc.stderr
    assert len(proc.stderr.strip().splitlines()) == 1


def test_custom_config_schema_is_strict(session_dir, tmp_path):
    cfg = json.loads(CONFIG.read_text())
    cfg["code"] = "alert(1)"
    bad = tmp_path / "c.json"
    bad.write_text(json.dumps(cfg))
    with pytest.raises(rs.ConfigError, match="unknown key"):
        rs.make_server(RECORDS, session_dir, labeling=True, failure_mode="fm",
                       labels=tmp_path / "l.jsonl", config=bad)  # fmt: skip


# ---- subcommands -------------------------------------------------------------------------


def wait_for(path, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if path.exists():
            return
        time.sleep(0.05)
    raise AssertionError(f"{path} never appeared")


def spawn(session_dir, *extra):
    return subprocess.Popen(
        [sys.executable, str(SCRIPT), "serve", "--traces", str(TRACES), "--dir", str(session_dir),
         *extra], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)  # fmt: skip


def test_stop_removes_session_files(session_dir):
    proc = spawn(session_dir)
    try:
        wait_for(session_dir / "server.json")
        out = subprocess.run([sys.executable, str(SCRIPT), "stop", "--dir", str(session_dir)],
                             capture_output=True, text=True, timeout=30)  # fmt: skip
        assert out.returncode == 0
        assert proc.wait(timeout=15) == 0
        assert not (session_dir / "server.json").exists()
        assert not (session_dir / "token").exists()
    finally:
        proc.kill()
        proc.communicate()


def test_server_exits_after_idle_timeout(session_dir):
    proc = spawn(session_dir, "--idle-timeout", "1")
    try:
        assert proc.wait(timeout=20) == 0
        assert not (session_dir / "server.json").exists()
        assert not (session_dir / "token").exists()
    finally:
        proc.kill()
        proc.communicate()


def test_stop_without_server_exits_1(session_dir):
    session_dir.mkdir(parents=True)
    out = subprocess.run([sys.executable, str(SCRIPT), "stop", "--dir", str(session_dir)],
                         capture_output=True, text=True, timeout=30)  # fmt: skip
    assert out.returncode == 1 and "no running server" in out.stderr


def test_inspect(capsys):
    assert rs.main(["inspect", str(TRACES)]) == 0
    out = capsys.readouterr().out
    assert "records: 6" in out
    assert "input/output/steps present: input, output, steps" in out
    assert "source: real=3, synthetic=1, unset=2" in out


def test_inspect_rejects_bad_files(tmp_path, monkeypatch, capsys):
    dup = tmp_path / "dup.jsonl"
    dup.write_text('{"id": "a"}\n{"id": "a"}\n')
    with pytest.raises(SystemExit) as exc:
        rs.main(["inspect", str(dup)])
    assert exc.value.code == 1 and "duplicate id" in capsys.readouterr().err
    big = tmp_path / "big.jsonl"
    big.write_text('{"id": "a", "input": "' + "x" * 3000 + '"}\n')
    monkeypatch.setattr(rs, "MAX_LINE_BYTES", 1000)
    with pytest.raises(SystemExit) as exc:
        rs.main(["inspect", str(big)])
    assert exc.value.code == 1 and "longer than" in capsys.readouterr().err
    noid = tmp_path / "noid.jsonl"
    noid.write_text('{"input": "x"}\n')
    with pytest.raises(SystemExit):
        rs.main(["inspect", str(noid)])


def test_prepare_writes_valid_graph_and_samples(tmp_path, capsys):
    words = ["alpha", "beta", "gamma", "delta", "kappa", "omega"]
    path = tmp_path / "many.jsonl"
    path.write_text("".join(
        json.dumps({"id": f"r{i}", "input": f"{words[i % 6]} question {i}",
                    "output": f"{words[(i + 1) % 6]} answer"}) + "\n" for i in range(60)))  # fmt: skip
    out = tmp_path / "session"
    assert rs.main(["prepare", str(path), "--dir", str(out), "--k", "4", "--seed", "3"]) == 0
    graph = json.loads((out / "graph.json").read_text())
    samples = json.loads((out / "samples.json").read_text())
    rs.check(graph, rs.GRAPH)
    rs.check(samples, rs.SAMPLES)
    assert graph["seed"] == 3 and len(graph["nodes"]) == 60
    assert sum(c["size"] for c in graph["clusters"]) == 60
    ids = [s["trace_id"] for s in samples["samples"]]
    assert len(ids) == 20 and len(set(ids)) == 20  # N above 50: the initial sample
    small = tmp_path / "small.jsonl"
    small.write_text(TRACES.read_text())
    assert rs.main(["prepare", str(small), "--dir", str(tmp_path / "s2")]) == 0
    assert len(json.loads((tmp_path / "s2" / "samples.json").read_text())["samples"]) == 6


def test_prepare_clusters_on_text_and_labels_reasons(tmp_path):
    rows = []
    for i in range(60):
        topic = "refund invoice payment billing" if i % 2 else "weather forecast rain storm"
        rows.append({"id": f"r{i}", "input": f"{topic} question {i}", "output": f"{topic} reply"})
    path = tmp_path / "two.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = tmp_path / "session"
    assert rs.main(["prepare", str(path), "--dir", str(out), "--k", "2"]) == 0
    graph = json.loads((out / "graph.json").read_text())
    by_parity = {}
    for node in graph["nodes"]:
        by_parity.setdefault(int(node["trace_id"][1:]) % 2, set()).add(node["cluster"])
    assert len(by_parity[0]) == 1 and len(by_parity[1]) == 1
    assert by_parity[0] != by_parity[1]  # the two topics land in different clusters
    samples = json.loads((out / "samples.json").read_text())["samples"]
    assert {s["reason"] for s in samples} == {"cluster", "random"}
    assert len(samples) == 20


def test_cluster_features_flattens_trace():
    rec = {
        "id": "x",
        "input": {"q": 1},
        "output": "out",
        "steps": [
            {"role": "user", "type": "message", "content": "hello"},
            {"role": "assistant", "type": "tool_call", "content": "call"},
        ],
    }
    feats = rs.cluster_features(rec)
    assert "hello" in feats["text"] and "out" in feats["text"] and "call" in feats["text"]
    assert (feats["steps"], feats["tool_calls"]) == (2, 1)
    assert rs.cluster_features({"id": "y"}) == {"text": "", "steps": 0, "tool_calls": 0}


def test_push_samples_patterns_and_suggestions(srv, session_dir, tmp_path, capsys):
    _, c = srv
    f = tmp_path / "s.json"
    f.write_text(json.dumps([sug()]))  # a bare list is accepted
    assert rs.main(["push", "--dir", str(session_dir), "--kind", "suggestions", str(f)]) == 0
    c.post("/api/reviewed", {"reviewed": ["t1"]})
    assert len(c.get("/api/suggestions")[2]["suggestions"]) == 1
    f.write_text(json.dumps({"samples": [{"trace_id": "t4", "reason": "breadth"}]}))
    assert rs.main(["push", "--dir", str(session_dir), "--kind", "samples", str(f)]) == 0
    assert c.get("/api/samples")[2]["samples"][0]["trace_id"] == "t4"
    f.write_text(json.dumps({"samples": [{"trace_id": "t4", "reason": "bogus"}]}))
    with pytest.raises(SystemExit) as exc:
        rs.main(["push", "--dir", str(session_dir), "--kind", "samples", str(f)])
    assert exc.value.code == 1 and "HTTP 400" in capsys.readouterr().err


def test_push_without_server_exits_1(session_dir, tmp_path):
    f = tmp_path / "x.json"
    f.write_text("[]")
    session_dir.mkdir(parents=True)
    with pytest.raises(SystemExit) as exc:
        rs.main(["push", "--dir", str(session_dir), "--kind", "samples", str(f)])
    assert exc.value.code == 1


def test_counts_subcommand(tmp_path, capsys):
    path = tmp_path / "l.jsonl"
    rows = [("t1", "Pass", "random"), ("t1", "Fail", "random"), ("t2", "Pass", "suggestion"),
            ("t3", "Defer", "cluster"), ("t4", "Fail", "cluster")]  # fmt: skip
    path.write_text("".join(json.dumps({
        "trace_id": t, "failure_mode": "fm", "label": lab, "borderline": False, "source": src,
        "note": "", "labeler": "human", "ts": "2026-11-01T00:00:00Z"}) + "\n"
        for t, lab, src in rows))  # fmt: skip
    assert rs.main(["counts", "--labels", str(path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert (out["Pass"], out["Fail"], out["Defer"]) == (1, 2, 1)
    assert out["by_source"]["random"] == {"Pass": 0, "Fail": 1}
    assert out["by_source"]["cluster"] == {"Pass": 0, "Fail": 1}
    assert out["by_source"]["suggestion"] == {"Pass": 1, "Fail": 0}
    assert out["test_eligible"] == {"Pass": 0, "Fail": 2}
    path.write_text('{"trace_id": "t1"}\n')
    with pytest.raises(SystemExit) as exc:
        rs.main(["counts", "--labels", str(path)])
    assert exc.value.code == 1


def test_selftest_passes_on_running_server(srv, session_dir, capsys):
    assert rs.main(["selftest", "--dir", str(session_dir)]) == 0
    assert "selftest ok" in capsys.readouterr().out


def test_selftest_without_server_exits_1(session_dir):
    session_dir.mkdir(parents=True)
    with pytest.raises(SystemExit) as exc:
        rs.main(["selftest", "--dir", str(session_dir)])
    assert exc.value.code == 1
