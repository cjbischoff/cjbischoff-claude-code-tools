"use strict";

/*
 * Review app client for review_server.py. Three views: Content (read a trace, add notes,
 * label), Map (2-D cluster scatter), Progress (counts).
 *
 * Safety: trace text is never parsed as markup. The server sends a block tree and this file
 * builds DOM with createElement, createTextNode, and textContent only. Links open only for
 * http and https. Every POST carries the X-Evals-Token header. State saves on every change,
 * so there is no save shortcut. The server owns suggestion visibility, label resolution,
 * counters, and order.
 *
 * The pure logic (DOM builder, key guard, token fetch, saver, quote math) is exported for
 * node:test through module.exports. In the browser the file boots the app.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else if (root.document) {
    api.boot(root.document, root);
  }
})(typeof self !== "undefined" ? self : globalThis, function () {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const TOKEN_HEADER = "X-Evals-Token";
  const SAFE_HREF = /^https?:\/\//i; // links open only for http and https
  const NOTE_SAVE_DELAY_MS = 500; // debounce for typing in a notes field
  const MAP_NODE_RADIUS = 0.022; // scatter node radius in viewBox units (-1..1 space)
  const CLUSTER_COLORS = 10; // number of .c0 to .c9 classes in app.css
  const LABEL_KEYS = { Pass: "1", Fail: "2", Defer: "D" }; // hints shown on the buttons
  // Keys that act when no text field has focus. Letters are matched in lower case.
  const KEY_ACTIONS = {
    1: "pass",
    2: "fail",
    d: "defer",
    ArrowLeft: "prev",
    ArrowUp: "prev",
    ArrowRight: "next",
    ArrowDown: "next",
  };

  // ---- DOM builder -------------------------------------------------------------------

  function append(doc, parent, kid) {
    if (kid === null || kid === undefined || kid === false) return;
    if (Array.isArray(kid)) {
      kid.forEach((k) => append(doc, parent, k));
    } else if (typeof kid === "string") {
      parent.appendChild(doc.createTextNode(kid));
    } else {
      parent.appendChild(kid);
    }
  }

  /**
   * Create an element. Text goes in through text nodes or textContent, never as markup.
   *
   * @param {Document} doc Document (or a test double).
   * @param {string} tag Tag name.
   * @param {Object} [props] Keys: text, class, on ({event: handler}), value, checked,
   *   disabled, or any attribute name.
   * @param {Array} [kids] Child nodes, strings, or nested arrays.
   * @returns {Element} The new element.
   */
  function el(doc, tag, props, kids) {
    const node = doc.createElement(tag);
    const p = props || {};
    Object.keys(p).forEach((key) => {
      const val = p[key];
      if (val === undefined || val === null || val === false) return;
      if (key === "text") node.textContent = val;
      else if (key === "class") node.className = val;
      else if (key === "on") Object.keys(val).forEach((ev) => node.addEventListener(ev, val[ev]));
      else if (key === "value" || key === "checked" || key === "disabled") node[key] = val;
      else node.setAttribute(key, val === true ? "" : String(val));
    });
    append(doc, node, kids || []);
    return node;
  }

  /**
   * Create an SVG element with the exact SVG namespace.
   *
   * @param {Document} doc Document (or a test double).
   * @param {string} tag SVG tag name.
   * @param {Object} [attrs] Attribute map. The key text sets textContent.
   * @param {Array} [kids] Child nodes.
   * @returns {Element} The new element.
   */
  function svg(doc, tag, attrs, kids) {
    const node = doc.createElementNS(SVG_NS, tag);
    const a = attrs || {};
    Object.keys(a).forEach((key) => {
      if (key === "text") node.textContent = a[key];
      else if (key === "on") Object.keys(a.on).forEach((ev) => node.addEventListener(ev, a.on[ev]));
      else node.setAttribute(key, String(a[key]));
    });
    append(doc, node, kids || []);
    return node;
  }

  /**
   * Build DOM nodes for inline tree nodes (text, code, strong, em, a, mark).
   *
   * @param {Document} doc Document (or a test double).
   * @param {Array<Object>} nodes Inline nodes from the server.
   * @returns {Array<Node>} DOM nodes. An unknown node type becomes its text, if any.
   */
  function buildInline(doc, nodes) {
    return (Array.isArray(nodes) ? nodes : []).map((n) => {
      const kids = Array.isArray(n.c) ? buildInline(doc, n.c) : [];
      switch (n.t) {
        case "text":
          return doc.createTextNode(String(n.c));
        case "code":
          return el(doc, "code", { text: String(n.c) });
        case "strong":
        case "em":
          return el(doc, n.t, {}, kids);
        case "a":
          if (typeof n.href === "string" && SAFE_HREF.test(n.href)) {
            return el(doc, "a", { href: n.href, rel: "noopener noreferrer", target: "_blank" }, kids);
          }
          return el(doc, "span", {}, kids); // unsafe link: plain text
        case "mark":
          return el(doc, "mark", { class: "hl", "data-id": n.id }, kids);
        default:
          return typeof n.c === "string" ? doc.createTextNode(n.c) : el(doc, "span", {}, kids);
      }
    });
  }

  /**
   * Build DOM nodes for block tree nodes (p, h, ul, ol, li, pre, blockquote).
   *
   * @param {Document} doc Document (or a test double).
   * @param {Array<Object>} blocks Block nodes from the server.
   * @returns {Array<Node>} DOM nodes.
   */
  function buildBlocks(doc, blocks) {
    return (Array.isArray(blocks) ? blocks : []).map((b) => {
      if (b.t === "pre") {
        const text = (Array.isArray(b.c) ? b.c : []).map((n) => String(n.c)).join("");
        return el(doc, "pre", {}, [el(doc, "code", { text })]);
      }
      if (b.t === "ul" || b.t === "ol") return el(doc, b.t, {}, buildBlocks(doc, b.c));
      const level = Math.min(6, Math.max(1, Number(b.level) || 1));
      const tag = b.t === "h" ? "h" + level : b.t === "li" || b.t === "blockquote" ? b.t : "p";
      // a string child on an unknown block type is shown as text, never as markup
      return el(doc, tag, {}, typeof b.c === "string" ? [b.c] : buildInline(doc, b.c));
    });
  }

  // ---- Key guard, token, saver, quote math ----------------------------------------------

  /**
   * True when keystrokes belong to a text field.
   *
   * @param {EventTarget} target Event target.
   * @returns {boolean} Whether the target is an input, textarea, select, or editable element.
   */
  function isTyping(target) {
    if (!target) return false;
    const tag = String(target.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || !!target.isContentEditable;
  }

  /**
   * Map a keydown event to an app action. Returns null while a text field has focus or a
   * modifier key is held (so Cmd or Ctrl combinations are never handled).
   *
   * @param {{key: string, target: EventTarget, metaKey: boolean, ctrlKey: boolean,
   *   altKey: boolean}} ev Keyboard event.
   * @returns {?string} One of pass, fail, defer, prev, next, or null.
   */
  function keyAction(ev) {
    if (ev.metaKey || ev.ctrlKey || ev.altKey || isTyping(ev.target)) return null;
    const key = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
    return Object.prototype.hasOwnProperty.call(KEY_ACTIONS, key) ? KEY_ACTIONS[key] : null;
  }

  /**
   * Create the HTTP client. POST requests carry the X-Evals-Token header. The token comes
   * from GET /api/session once and is fetched again after one 403.
   *
   * @param {Function} fetchFn A fetch function.
   * @returns {{get: Function, post: Function}} Client with JSON get and post.
   */
  function createApi(fetchFn) {
    let token = null;
    async function getToken(refresh) {
      if (!token || refresh) {
        const resp = await fetchFn("/api/session");
        token = (await resp.json()).token;
      }
      return token;
    }
    async function done(resp) {
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(body.error || "HTTP " + resp.status);
      return body;
    }
    async function post(path, body) {
      const send = async (refresh) =>
        fetchFn(path, {
          method: "POST",
          headers: { "Content-Type": "application/json", [TOKEN_HEADER]: await getToken(refresh) },
          body: JSON.stringify(body),
        });
      let resp = await send(false);
      if (resp.status === 403) resp = await send(true);
      return done(resp);
    }
    return { get: async (path) => done(await fetchFn(path)), post };
  }

  /**
   * Create a saver: each change triggers one save, and changes made while a save runs are
   * coalesced into one more save of the latest state.
   *
   * @param {Function} send Async function that sends a body.
   * @param {Function} [onError] Called with the error when a save fails.
   * @returns {{change: Function}} change(body) takes a body or a function returning the
   *   body (called at send time) and returns a promise that settles when saving is idle.
   */
  function createSaver(send, onError) {
    let running = null;
    let pending = null;
    async function drain() {
      while (pending) {
        const item = pending;
        pending = null;
        try {
          await send(typeof item.body === "function" ? item.body() : item.body);
        } catch (err) {
          if (onError) onError(err);
        }
      }
    }
    function change(body) {
      pending = { body };
      if (!running) {
        running = drain().finally(() => {
          running = null;
        });
      }
      return running;
    }
    return { change };
  }

  /**
   * Occurrence index of a selection: the 0-based index among non-overlapping matches of
   * the quote in the step text, scanning from the start (the server counts the same way).
   *
   * @param {string} text Plain text of the step (the concatenated text nodes).
   * @param {string} quote Selected text.
   * @param {number} start Offset of the selection start in the text.
   * @returns {?number} The occurrence, or null when no counted match starts at `start`.
   */
  function quoteOccurrence(text, quote, start) {
    if (!quote) return null;
    let at = text.indexOf(quote);
    let n = 0;
    while (at >= 0 && at < start) {
      n += 1;
      at = text.indexOf(quote, at + quote.length);
    }
    return at === start ? n : null;
  }

  // ---- App ---------------------------------------------------------------------------------

  function newId(prefix) {
    return prefix + "-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8);
  }

  /**
   * Start the app: load state, build the shell, render the first view.
   *
   * @param {Document} doc The page document.
   * @param {Window} win The page window.
   * @returns {Promise<void>} Resolves after the first render.
   */
  async function boot(doc, win) {
    const api = createApi((url, opts) => win.fetch(url, opts));
    const S = {
      cfg: null, samples: [], reviewed: [], annotations: [], graph: null, patterns: [],
      labels: {}, counts: null, current: null, trace: null, view: "content", selection: null,
      draft: { note: "", borderline: false },
    }; // fmt: skip
    const $ = (tag, props, kids) => el(doc, tag, props, kids);
    let statusEl;
    let viewEl;
    const tabs = {};

    function setStatus(text, isError) {
      statusEl.textContent = text;
      statusEl.className = isError ? "status error" : "status";
    }
    const onError = (err) => setStatus("Save failed: " + err.message, true);
    const saveAnnotations = createSaver((b) => api.post("/api/annotations", b), onError);
    const saveReviewed = createSaver((b) => api.post("/api/reviewed", b), onError);
    const saved = (p) => p.then(() => setStatus("Saved"));

    const ids = () => S.samples.map((s) => s.trace_id);
    const position = () => ids().indexOf(S.current);
    const labeling = () => S.cfg.labeling;

    async function refreshLabels() {
      if (!labeling()) return;
      const got = await api.get("/api/labels");
      S.labels = got.labels;
      S.counts = got.counts;
    }

    async function open(id) {
      S.current = id;
      S.selection = null;
      S.trace = await api.get("/api/traces/" + encodeURIComponent(id));
      const mine = S.labels[id];
      S.draft = { note: mine ? mine.note : "", borderline: mine ? mine.borderline : false };
      render();
    }

    async function go(delta) {
      const list = ids();
      const next = list[position() + delta];
      if (next !== undefined) await open(next);
    }

    // -- labeling --
    async function setLabel(label) {
      if (!labeling() || !S.current) return;
      const body = { trace_id: S.current, label, borderline: S.draft.borderline, note: S.draft.note };
      try {
        await api.post("/api/labels", body);
        await refreshLabels();
        setStatus("Saved " + label + " for " + S.current);
        if (position() < ids().length - 1) await go(1);
        else render();
      } catch (err) {
        onError(err);
      }
    }

    // -- notes and review --
    async function reloadTrace() {
      S.trace = await api.get("/api/traces/" + encodeURIComponent(S.current));
      render();
    }

    async function addNote(step, quote, occurrence) {
      const id = newId("a");
      S.annotations.push({
        id, trace_id: S.current, step, quote, occurrence, note: "", created: new Date().toISOString(),
      }); // fmt: skip
      S.selection = null;
      await saved(saveAnnotations.change(() => ({ annotations: S.annotations })));
      await reloadTrace();
      const box = viewEl.querySelector('[data-note="' + id + '"] textarea');
      if (box) box.focus();
    }

    async function deleteNote(id) {
      S.annotations = S.annotations.filter((a) => a.id !== id);
      await saved(saveAnnotations.change(() => ({ annotations: S.annotations })));
      await reloadTrace();
    }

    async function toggleReviewed() {
      const on = S.reviewed.includes(S.current);
      S.reviewed = on ? S.reviewed.filter((i) => i !== S.current) : S.reviewed.concat(S.current);
      await saved(saveReviewed.change(() => ({ reviewed: S.reviewed })));
      await reloadTrace();
    }

    async function setSuggestion(sug, state) {
      try {
        await api.post("/api/suggestions", { suggestions: [Object.assign({}, sug, { state })] });
        setStatus("Saved");
        await reloadTrace();
      } catch (err) {
        onError(err);
      }
    }

    function captureSelection(stepIndex, body) {
      const sel = doc.getSelection ? doc.getSelection() : null;
      if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return;
      const range = sel.getRangeAt(0);
      if (!body.contains(range.startContainer) || !body.contains(range.endContainer)) return;
      const quote = range.toString();
      if (!quote.trim()) return;
      const before = doc.createRange();
      before.selectNodeContents(body);
      before.setEnd(range.startContainer, range.startOffset);
      const occurrence = quoteOccurrence(body.textContent, quote, before.toString().length);
      S.selection = { step: stepIndex, quote, occurrence };
      renderSide();
    }

    // -- content view --
    function stepCard(step) {
      const body = $("div", { class: "body" }, buildBlocks(doc, step.blocks));
      if (!labeling()) {
        body.addEventListener("mouseup", () => captureSelection(step.index, body));
        body.addEventListener("click", (ev) => {
          const id = ev.target.getAttribute && ev.target.getAttribute("data-id");
          const box = id && viewEl.querySelector('[data-note="' + id + '"] textarea');
          if (box) box.focus();
        });
      }
      const suggested = new Set(S.trace.suggestions.map((x) => x.id));
      body.querySelectorAll("mark").forEach((m) => {
        if (suggested.has(m.getAttribute("data-id"))) m.className = "hl suggestion";
      });
      return $("article", { class: "step role-" + step.role, "data-step": step.index }, [
        $("header", {}, [
          $("span", { class: "role", text: step.role }),
          $("span", { class: "kind", text: step.type }),
          step.name ? $("span", { class: "name", text: step.name }) : null,
        ]),
        body,
      ]);
    }

    function fieldCard(field) {
      return $("section", { class: "field" }, [
        $("h3", { text: field.label }),
        field.missing
          ? $("p", { class: "missing", text: "(missing in this record)" })
          : $("div", { class: "body" }, buildBlocks(doc, field.blocks)),
      ]);
    }

    function noteCard(note) {
      const input = $("textarea", { rows: 2, "aria-label": "Note", value: note.note });
      let timer = null;
      const save = () => {
        const mine = S.annotations.find((a) => a.id === note.id);
        if (!mine) return;
        mine.note = input.value;
        saved(saveAnnotations.change(() => ({ annotations: S.annotations })));
      };
      input.addEventListener("input", () => {
        win.clearTimeout(timer);
        timer = win.setTimeout(save, NOTE_SAVE_DELAY_MS);
      });
      input.addEventListener("change", () => {
        win.clearTimeout(timer);
        save();
      });
      const where = note.step < 0 ? "Whole trace" : "Step " + (note.step + 1);
      return $("div", { class: "note", "data-note": note.id }, [
        $("div", { class: "note-head" }, [
          $("span", { text: where }),
          note.anchored ? null : $("span", { class: "badge warn", text: "quote not found" }),
          $("button", { type: "button", class: "link", text: "Delete", on: { click: () => deleteNote(note.id) } }),
        ]),
        note.quote ? $("blockquote", { class: "quote", text: note.quote }) : null,
        input,
      ]);
    }

    function suggestionCard(sug) {
      return $("div", { class: "suggestion" }, [
        $("div", { class: "note-head" }, [
          $("strong", { text: sug.failure_mode_id }),
          $("span", { class: "badge", text: sug.state }),
        ]),
        sug.quote ? $("blockquote", { class: "quote", text: sug.quote }) : null,
        $("p", { text: sug.reason }),
        $("div", { class: "row" }, [
          $("button", { type: "button", text: "Accept", disabled: sug.state === "accepted", on: { click: () => setSuggestion(sug, "accepted") } }),
          $("button", { type: "button", text: "Dismiss", on: { click: () => setSuggestion(sug, "dismissed") } }),
        ]),
      ]);
    }

    function labelPanel() {
      const mine = S.labels[S.current];
      const note = $("textarea", { rows: 4, "aria-label": "Label note", value: S.draft.note });
      note.addEventListener("input", () => {
        S.draft.note = note.value;
      });
      const borderline = $("input", { type: "checkbox", checked: S.draft.borderline });
      borderline.addEventListener("change", () => {
        S.draft.borderline = borderline.checked;
      });
      const c = S.counts;
      const queue = ids().length;
      return [
        $("h2", { text: S.cfg.failure_mode }),
        $("p", { class: "counter", text: "position " + (position() + 1) + " of " + queue + ", " + c.unlabeled + " unlabeled" }),
        $("p", { class: "muted", text: "Pass " + c.Pass + ", Fail " + c.Fail + ", Defer " + c.Defer }),
        $("div", { class: "row labels" }, S.cfg.labels.map((label) =>
          $("button", {
            type: "button", class: "label-" + label.toLowerCase() + (mine && mine.label === label ? " active" : ""),
            text: label + " (" + LABEL_KEYS[label] + ")", on: { click: () => setLabel(label) },
          }))),
        $("label", { class: "check" }, [borderline, " Borderline"]),
        $("label", { class: "block" }, ["Notes", note]),
        $("p", { class: "muted", text: "Keys: 1 Pass, 2 Fail, D Defer, arrows move. Inactive while typing." }),
      ];
    }

    function notesPanel() {
      const t = S.trace;
      const done = S.reviewed.includes(S.current);
      const total = ids().length;
      const sel = S.selection;
      return [
        $("p", { class: "counter", text: "position " + (position() + 1) + " of " + total + ", " + S.reviewed.length + " reviewed" }),
        $("button", { type: "button", class: done ? "active" : "", text: done ? "Reviewed (click to undo)" : "Done reviewing", on: { click: toggleReviewed } }),
        $("h2", { text: "Notes" }),
        sel
          ? $("div", { class: "selection" }, [
              $("blockquote", { class: "quote", text: sel.quote }),
              sel.occurrence === null
                ? $("p", { class: "muted", text: "This text overlaps another match. Select a longer phrase." })
                : $("button", { type: "button", text: "Add note on selection", on: { click: () => addNote(sel.step, sel.quote, sel.occurrence) } }),
            ])
          : $("p", { class: "muted", text: "Select text in a step to add a note." }),
        $("button", { type: "button", class: "secondary", text: "Add note on whole trace", on: { click: () => addNote(-1, "", 0) } }),
        t.annotations.map(noteCard),
        done ? $("h2", { text: "Suggestions" }) : null,
        done ? (t.suggestions.length ? t.suggestions.map(suggestionCard) : $("p", { class: "muted", text: "None for this trace." })) : $("p", { class: "muted", text: "Suggestions appear after you mark this trace reviewed." }),
      ];
    }

    function renderSide() {
      const side = viewEl.querySelector(".side");
      if (!side || !S.trace) return;
      side.replaceChildren();
      append(doc, side, labeling() ? labelPanel() : notesPanel());
    }

    function renderContent() {
      if (!S.samples.length) {
        viewEl.replaceChildren($("p", { class: "empty", text: "No samples yet. Run review_server.py prepare, or push samples." }));
        return;
      }
      const list = $("nav", { class: "list", "aria-label": "Traces" }, S.samples.map((s) => {
        const mine = S.labels[s.trace_id];
        const mark = labeling() ? (mine ? mine.label : "") : S.reviewed.includes(s.trace_id) ? "done" : "";
        return $("button", {
          type: "button", class: "item" + (s.trace_id === S.current ? " current" : ""),
          on: { click: () => open(s.trace_id) },
        }, [$("span", { class: "id", text: s.trace_id }), $("span", { class: "reason", text: s.reason }), $("span", { class: "mark", text: mark })]);
      }));
      const main = $("section", { class: "trace" }, [
        $("div", { class: "row" }, [
          $("button", { type: "button", text: "Previous", disabled: position() <= 0, on: { click: () => go(-1) } }),
          $("button", { type: "button", text: "Next", disabled: position() >= ids().length - 1, on: { click: () => go(1) } }),
          $("h2", { text: S.current || "" }),
        ]),
        S.trace
          ? S.trace.layout === "custom" ? S.trace.fields.map(fieldCard) : S.trace.steps.map(stepCard)
          : $("p", { class: "muted", text: "Choose a trace." }),
      ]);
      viewEl.replaceChildren($("div", { class: "content" }, [list, main, $("aside", { class: "side", "aria-label": "Review" })]));
      renderSide();
    }

    // -- map view --
    function renderMap() {
      if (!S.graph) {
        viewEl.replaceChildren($("p", { class: "empty", text: "No graph yet. Run review_server.py prepare." }));
        return;
      }
      const sampled = new Set(ids());
      const done = new Set(S.reviewed);
      const circles = S.graph.nodes.map((n) => {
        const open_ = () => {
          S.view = "content";
          return open(n.trace_id);
        };
        return svg(doc, "circle", {
          cx: n.x, cy: -n.y, r: MAP_NODE_RADIUS, tabindex: 0, role: "button",
          class: "node c" + (n.cluster % CLUSTER_COLORS) + (sampled.has(n.trace_id) ? " sampled" : "") + (done.has(n.trace_id) ? " reviewed" : ""),
          "aria-label": "Trace " + n.trace_id + ", cluster " + n.cluster,
          on: { click: open_, keydown: (ev) => { if (ev.key === "Enter") open_(); } },
        }, [svg(doc, "title", { text: n.trace_id + " (cluster " + n.cluster + ")" })]);
      });
      const plot = svg(doc, "svg", { viewBox: "-1.1 -1.1 2.2 2.2", class: "plot", role: "group", "aria-label": "Cluster map" }, circles);
      const legend = $("ul", { class: "legend" }, S.graph.clusters.map((c) => {
        const seen = S.graph.nodes.filter((n) => n.cluster === c.id && done.has(n.trace_id)).length;
        return $("li", {}, [
          $("span", { class: "swatch c" + (c.id % CLUSTER_COLORS) }),
          "Cluster " + c.id + ": " + c.size + " traces, " + seen + " reviewed",
        ]);
      }));
      viewEl.replaceChildren($("div", { class: "map" }, [plot, legend]));
    }

    // -- progress view --
    function renderProgress() {
      const rows = [["Samples", ids().length], ["Reviewed", S.reviewed.length], ["Notes", S.annotations.length]];
      if (labeling() && S.counts) {
        const c = S.counts;
        rows.push(["Pass", c.Pass], ["Fail", c.Fail], ["Defer", c.Defer], ["Borderline", c.borderline],
          ["Unlabeled", c.unlabeled], ["Test-eligible Pass", c.test_eligible.Pass], ["Test-eligible Fail", c.test_eligible.Fail]);
      }
      const table = $("table", {}, rows.map((r) => $("tr", {}, [$("th", { text: r[0], scope: "row" }), $("td", { text: String(r[1]) })])));
      const modes = S.patterns.length
        ? S.patterns.map((m) => $("li", {}, [$("strong", { text: m.name }), " (" + m.count + "): " + m.definition]))
        : [$("li", { class: "muted", text: "No failure modes yet." })];
      viewEl.replaceChildren($("div", { class: "progress" }, [
        $("h2", { text: "Progress" }), table,
        $("h2", { text: "Failure modes" }), $("p", { class: "muted", text: "Counts come from diversity sampling, not prevalence." }),
        $("ul", {}, modes),
      ]));
    }

    function render() {
      Object.keys(tabs).forEach((k) => tabs[k].setAttribute("aria-pressed", String(k === S.view)));
      ({ content: renderContent, map: renderMap, progress: renderProgress })[S.view]();
    }

    // -- shell --
    statusEl = $("span", { class: "status", role: "status", text: "Loading" });
    viewEl = $("main", { id: "view" });
    const nav = $("nav", { class: "tabs" }, ["content", "map", "progress"].map((name) => {
      tabs[name] = $("button", { type: "button", text: name[0].toUpperCase() + name.slice(1), on: { click: () => { S.view = name; render(); } } });
      return tabs[name];
    }));
    const appEl = doc.getElementById("app");
    appEl.replaceChildren($("header", { class: "bar" }, [$("h1", { text: "Trace review" }), nav, statusEl]), viewEl);

    doc.addEventListener("keydown", (ev) => {
      const action = S.cfg && S.view === "content" ? keyAction(ev) : null;
      if (!action) return;
      if (action === "prev" || action === "next") go(action === "prev" ? -1 : 1);
      else if (labeling()) setLabel(action[0].toUpperCase() + action.slice(1));
      else return;
      ev.preventDefault();
    });

    try {
      const [cfg, samples, reviewed, annotations, patterns] = await Promise.all([
        api.get("/api/config"), api.get("/api/samples"), api.get("/api/reviewed"),
        api.get("/api/annotations"), api.get("/api/patterns"),
      ]);
      S.cfg = cfg;
      S.samples = samples.samples;
      S.reviewed = reviewed.reviewed;
      S.annotations = annotations.annotations;
      S.patterns = patterns.failure_modes;
      S.graph = await api.get("/api/graph").catch(() => null);
      await refreshLabels();
      setStatus(cfg.labeling ? "Labeling mode: " + cfg.failure_mode : "Error analysis");
      if (S.samples.length) await open(S.samples[0].trace_id);
      else render();
    } catch (err) {
      setStatus("Load failed: " + err.message, true);
    }
  }

  return { el, svg, buildInline, buildBlocks, isTyping, keyAction, createApi, createSaver, quoteOccurrence, boot };
});
