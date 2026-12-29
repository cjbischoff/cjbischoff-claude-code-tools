"use strict";
// Client logic tests. Run with: node --test plugins/evals-kit/tests/js/*.test.js
// Node's built-in runner only. No packages, no browser: a small fake DOM stands in.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const APP_PATH = path.resolve(
  __dirname,
  "../../skills/error-discovery/scripts/assets/app.js",
);
const app = require(APP_PATH);

/** Fake document. Records every write to innerHTML so tests can assert there are none. */
function fakeDoc() {
  const spy = { innerHTML: [] };
  class Node {
    constructor(tag, ns) {
      this.tagName = tag.toUpperCase();
      this.namespaceURI = ns || null;
      this.attrs = {};
      this.kids = [];
      this.className = "";
      this._text = "";
      this.listeners = {};
    }
    setAttribute(k, v) {
      this.attrs[k] = v;
    }
    getAttribute(k) {
      return this.attrs[k];
    }
    appendChild(c) {
      this.kids.push(c);
      return c;
    }
    addEventListener(ev, fn) {
      this.listeners[ev] = fn;
    }
    set textContent(v) {
      this._text = String(v);
      this.kids = [];
    }
    get textContent() {
      return this._text + this.kids.map((k) => k.textContent).join("");
    }
    set innerHTML(v) {
      spy.innerHTML.push(v);
    }
  }
  class Text {
    constructor(data) {
      this.data = data;
    }
    get textContent() {
      return this.data;
    }
  }
  return {
    spy,
    createElement: (t) => new Node(t),
    createElementNS: (ns, t) => new Node(t, ns),
    createTextNode: (d) => new Text(d),
  };
}

function walk(node, out = []) {
  out.push(node);
  (node.kids || []).forEach((k) => walk(k, out));
  return out;
}

const key = (k, extra = {}) => ({ key: k, target: { tagName: "BODY" }, ...extra });

// ---- key guard ----

test("shortcut keys act when no text field has focus", () => {
  assert.equal(app.keyAction(key("1")), "pass");
  assert.equal(app.keyAction(key("2")), "fail");
  assert.equal(app.keyAction(key("d")), "defer");
  assert.equal(app.keyAction(key("D")), "defer");
  assert.equal(app.keyAction(key("ArrowLeft")), "prev");
  assert.equal(app.keyAction(key("ArrowUp")), "prev");
  assert.equal(app.keyAction(key("ArrowRight")), "next");
  assert.equal(app.keyAction(key("ArrowDown")), "next");
  assert.equal(app.keyAction(key("x")), null);
  assert.equal(app.keyAction(key("constructor")), null);
});

test("shortcut keys do nothing while a text field has focus", () => {
  for (const tagName of ["INPUT", "TEXTAREA", "SELECT", "textarea"]) {
    for (const k of ["1", "2", "d", "D", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"]) {
      assert.equal(app.keyAction({ key: k, target: { tagName } }), null, `${tagName} ${k}`);
    }
  }
  assert.equal(app.keyAction({ key: "1", target: { tagName: "DIV", isContentEditable: true } }), null);
});

test("no Cmd+S handler: modifier combinations are never handled", () => {
  for (const mod of ["metaKey", "ctrlKey", "altKey"]) {
    assert.equal(app.keyAction(key("s", { [mod]: true })), null);
    assert.equal(app.keyAction(key("1", { [mod]: true })), null);
  }
  const src = fs.readFileSync(APP_PATH, "utf8");
  assert.ok(!/key\s*===?\s*["']s["']/i.test(src), "app.js must not handle the s key");
});

// ---- token and POST ----

function fakeFetch() {
  const calls = [];
  let token = "tok-1";
  let rejectOnce = false;
  const fn = async (url, opts) => {
    calls.push({ url, opts });
    if (url === "/api/session") return { ok: true, status: 200, json: async () => ({ token }) };
    if (rejectOnce) {
      rejectOnce = false;
      return { ok: false, status: 403, json: async () => ({ error: "bad token" }) };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  };
  return {
    fn,
    calls,
    rotate() {
      token = "tok-2";
      rejectOnce = true;
    },
  };
}

test("every POST carries X-Evals-Token and the token is fetched once", async () => {
  const f = fakeFetch();
  const api = app.createApi(f.fn);
  await api.post("/api/reviewed", { reviewed: [] });
  await api.post("/api/annotations", { annotations: [] });
  const posts = f.calls.filter((c) => c.opts && c.opts.method === "POST");
  assert.equal(posts.length, 2);
  for (const p of posts) {
    assert.equal(p.opts.headers["X-Evals-Token"], "tok-1");
    assert.equal(p.opts.headers["Content-Type"], "application/json");
  }
  assert.equal(f.calls.filter((c) => c.url === "/api/session").length, 1);
});

test("a 403 refreshes the token once and retries", async () => {
  const f = fakeFetch();
  const api = app.createApi(f.fn);
  await api.post("/api/reviewed", { reviewed: [] });
  f.rotate();
  await api.post("/api/reviewed", { reviewed: ["a"] });
  const posts = f.calls.filter((c) => c.opts && c.opts.method === "POST");
  assert.deepEqual(
    posts.map((p) => p.opts.headers["X-Evals-Token"]),
    ["tok-1", "tok-1", "tok-2"],
  );
});

test("an error response throws with the server message", async () => {
  const api = app.createApi(async (url) =>
    url === "/api/session"
      ? { ok: true, status: 200, json: async () => ({ token: "t" }) }
      : { ok: false, status: 400, json: async () => ({ error: "bad body" }) },
  );
  await assert.rejects(api.post("/api/x", {}), /bad body/);
});

// ---- save on change ----

test("a change triggers exactly one save call", async () => {
  const sent = [];
  const saver = app.createSaver(async (b) => sent.push(b));
  await saver.change({ n: 1 });
  assert.deepEqual(sent, [{ n: 1 }]);
});

test("changes during a save coalesce into one more save of the latest state", async () => {
  const sent = [];
  let release;
  const gate = new Promise((r) => (release = r));
  const saver = app.createSaver(async (b) => {
    sent.push(b);
    if (sent.length === 1) await gate;
  });
  const first = saver.change({ n: 1 });
  saver.change({ n: 2 });
  const last = saver.change(() => ({ n: 3 })); // a function is read at send time
  release();
  await Promise.all([first, last]);
  assert.deepEqual(sent, [{ n: 1 }, { n: 3 }]);
});

test("a failed save reports the error and later saves still run", async () => {
  const errors = [];
  let n = 0;
  const saver = app.createSaver(
    async () => {
      if (++n === 1) throw new Error("disk full");
    },
    (e) => errors.push(e.message),
  );
  await saver.change({});
  await saver.change({});
  assert.deepEqual(errors, ["disk full"]);
  assert.equal(n, 2);
});

// ---- DOM builder ----

test("the DOM builder never sets innerHTML and keeps markup as text", () => {
  const doc = fakeDoc();
  const hostile = [
    { t: "p", c: [{ t: "text", c: "<script>alert(1)</script>" }, { t: "text", c: "<img src=x onerror=alert(2)>" }] },
    { t: "p", c: [{ t: "a", href: "javascript:alert(1)", c: [{ t: "text", c: "x" }] }] },
    { t: "p", c: [{ t: "a", href: "data:text/html,hi", c: [{ t: "text", c: "y" }] }] },
    { t: "p", c: [{ t: "a", href: "https://a.example/p", c: [{ t: "text", c: "ok" }] }] },
    { t: "pre", c: [{ t: "text", c: "<b>raw</b>" }] },
    { t: "p", c: [{ t: "mark", id: "a1", c: [{ t: "text", c: "hit" }] }] },
    { t: "script", c: "alert(3)" },
  ];
  const nodes = app.buildBlocks(doc, hostile);
  const all = nodes.flatMap((n) => walk(n));
  assert.equal(doc.spy.innerHTML.length, 0);
  assert.ok(!all.some((n) => n.tagName === "SCRIPT" || n.tagName === "IMG"));
  assert.equal(nodes[0].textContent, "<script>alert(1)</script><img src=x onerror=alert(2)>");
  const links = all.filter((n) => n.tagName === "A");
  assert.equal(links.length, 1);
  assert.equal(links[0].attrs.href, "https://a.example/p");
  assert.equal(links[0].attrs.rel, "noopener noreferrer");
  assert.equal(links[0].attrs.target, "_blank");
  assert.equal(nodes[1].textContent, "x"); // unsafe link is plain text
  assert.equal(nodes[2].textContent, "y");
  assert.equal(nodes[4].textContent, "<b>raw</b>");
  assert.equal(all.find((n) => n.tagName === "MARK").attrs["data-id"], "a1");
});

test("blocks map to the right elements and heading levels are clamped", () => {
  const doc = fakeDoc();
  const [h, ul, bq] = app.buildBlocks(doc, [
    { t: "h", level: 9, c: [{ t: "text", c: "T" }] },
    { t: "ul", c: [{ t: "li", c: [{ t: "strong", c: [{ t: "text", c: "b" }] }] }] },
    { t: "blockquote", c: [{ t: "code", c: "c" }] },
  ]);
  assert.equal(h.tagName, "H6");
  assert.deepEqual(walk(ul).map((n) => n.tagName).filter(Boolean), ["UL", "LI", "STRONG"]);
  assert.equal(bq.tagName, "BLOCKQUOTE");
});

test("SVG elements use the exact SVG namespace", () => {
  const doc = fakeDoc();
  const c = app.svg(doc, "circle", { cx: 1 });
  assert.equal(c.namespaceURI, "http://www.w3.org/2000/svg");
  assert.equal(c.attrs.cx, "1");
});

test("assets never use unsafe sinks", () => {
  const src = fs.readFileSync(APP_PATH, "utf8");
  for (const bad of ["innerHTML", "insertAdjacentHTML", "document.write", "eval("]) {
    assert.ok(!src.includes(bad), bad);
  }
});

// ---- quote math ----

test("quoteOccurrence counts non-overlapping matches from the start", () => {
  const text = "Refunds take 30 days. Refunds take 30 days.";
  assert.equal(app.quoteOccurrence(text, "Refunds", 0), 0);
  assert.equal(app.quoteOccurrence(text, "Refunds", 22), 1);
  assert.equal(app.quoteOccurrence(text, "Refunds", 5), null); // no counted match starts there
  assert.equal(app.quoteOccurrence("aaaa", "aa", 2), 1); // non-overlapping: matches at 0 and 2
  assert.equal(app.quoteOccurrence("aaaa", "aa", 1), null);
  assert.equal(app.quoteOccurrence(text, "", 0), null);
});
