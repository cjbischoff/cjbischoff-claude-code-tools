"""Render a markdown subset to a sanitized block tree.

Trace text never travels as HTML. This module parses text into a tree of plain dicts that
the review app turns into DOM with ``createElement`` and ``textContent``. Nothing here
emits markup, so a raw ``<script>`` in a trace is just a ``text`` node.

Tree shape (the allowlist is exactly these node names):

- Blocks: ``{"t": "p"|"h"|"ul"|"ol"|"li"|"pre"|"blockquote", "c": [...]}``. ``h`` also has
  ``"level"`` (1 to 6). ``ul`` and ``ol`` hold ``li`` blocks. ``p``, ``h``, ``li`` and
  ``blockquote`` hold inline nodes. ``pre`` holds one ``text`` node.
- Inline: ``{"t": "text", "c": str}``, ``{"t": "code", "c": str}``,
  ``{"t": "strong"|"em", "c": [inline...]}``, ``{"t": "a", "href": str, "c": [inline...]}``.
- ``apply_highlights`` adds ``{"t": "mark", "id": ..., "c": [...]}`` around quoted text.

Supported subset: fenced code, ATX headings, flat lists, blockquotes, paragraphs, code spans,
``**strong**``, ``*em*``, links and images. Not supported: nested lists, tables, HTML,
backslash escapes, and ``_`` emphasis (so ``snake_case`` stays text).

Parsing is linear: every delimiter lookup either consumes input or marks that delimiter
dead for the rest of the string, and nesting depth and node count are capped.
"""

import re
from functools import lru_cache
from urllib.parse import urlsplit

# Only these URL schemes become links. Anything else becomes plain text.
LINK_SCHEMES = frozenset({"http", "https"})

# Inline nesting deeper than this is kept as plain text (bounds recursion and rescans).
MAX_INLINE_DEPTH = 6

# Node budget per render() call. Past it the rest of the input becomes one text node.
# Chosen: keeps memory bounded for hostile input; real traces stay far below it.
MAX_NODES = 100_000

# Code spans use backtick runs of 1 to MAX_TICKS. Longer runs stay literal.
MAX_TICKS = 8

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)$")
_ULI = re.compile(r"^ *[-*+][ \t]+(.*)$")
_OLI = re.compile(r"^ *\d{1,9}[.)][ \t]+(.*)$")
_QUOTE = re.compile(r"^ {0,3}>[ ]?(.*)$")

_TICK_RUN = re.compile(r"`+")
_STAR_RUN = re.compile(r"\*+")
# A closing `**` or `*` must follow a non-space character. A closing `*` also must not touch
# another `*`. Fixed-width lookarounds keep these linear.
_STRONG_CLOSE = re.compile(r"(?<=\S)\*\*")
_EM_CLOSE = re.compile(r"(?<=[^\s*])\*(?!\*)")


class _Ctx:
    """Mutable node budget shared by one render() call."""

    def __init__(self):
        self.left = MAX_NODES


@lru_cache(maxsize=None)
def _special(star: bool, bracket: bool) -> "re.Pattern[str]":
    """Return the regex that finds the next live inline delimiter.

    Args:
        star: Include ``*``.
        bracket: Include ``[`` and ``![``.

    Returns:
        A compiled pattern. Backticks are always included.
    """
    parts = ["`"]
    if star:
        parts.append(r"\*")
    if bracket:
        parts.append(r"\[")
        parts.append(r"!(?=\[)")
    return re.compile("|".join(parts))


@lru_cache(maxsize=MAX_TICKS + 1)
def _tick_close(k: int) -> "re.Pattern[str]":
    """Return the regex for a backtick run of exactly ``k`` characters."""
    return re.compile("(?<!`)" + "`" * k + "(?!`)")


def _safe_href(url: str) -> bool:
    """Return True when ``url`` has an allowlisted scheme and a host."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme.lower() in LINK_SCHEMES and bool(parts.netloc)


def _add_text(nodes: list, s: str) -> None:
    """Append ``s`` as text, merging into a trailing text node."""
    if not s:
        return
    if nodes and nodes[-1]["t"] == "text":
        nodes[-1]["c"] += s
    else:
        nodes.append({"t": "text", "c": s})


def _inline(s: str, depth: int, ctx: _Ctx) -> list:
    """Parse inline markup in ``s``.

    Args:
        s: Text of one paragraph, heading, list item or quote.
        depth: Current nesting depth.
        ctx: Shared node budget.

    Returns:
        A list of inline nodes. Unmatched delimiters stay as text.
    """
    nodes: list = []
    n = len(s)
    if depth > MAX_INLINE_DEPTH or ctx.left <= 0:
        _add_text(nodes, s)
        return nodes
    i = 0  # scan position
    lit = 0  # start of the pending literal run
    star_strong = star_em = True  # False once no closer exists for the rest of s
    bracket_dead = False  # True once no link can ever match in s
    bracket_zone = 0  # `[` before this index cannot start a link
    while i < n and ctx.left > 0:
        zone = not bracket_dead and i < bracket_zone
        rx = _special(star_strong or star_em, not bracket_dead and not zone)
        m = rx.search(s, i, bracket_zone if zone else n)
        if m is None:
            if zone:
                i = bracket_zone
                continue
            break
        j = m.start()
        ch = s[j]
        if ch == "`":
            run_end = _TICK_RUN.match(s, j).end()
            k = run_end - j
            close = _tick_close(k).search(s, run_end) if k <= MAX_TICKS else None
            if close is None:
                i = run_end  # whole run is literal
                continue
            _add_text(nodes, s[lit:j])
            nodes.append({"t": "code", "c": s[run_end : close.start()]})
            ctx.left -= 1
            i = lit = close.end()
        elif ch == "*":
            made = False
            if j + 1 < n and s[j + 1] == "*":
                # `**`: the opener must not be followed by a space.
                if star_strong and j + 2 < n and not s[j + 2].isspace():
                    close = _STRONG_CLOSE.search(s, j + 3)
                    if close is None:
                        star_strong = False
                    else:
                        _add_text(nodes, s[lit:j])
                        inner = _inline(s[j + 2 : close.start()], depth + 1, ctx)
                        nodes.append({"t": "strong", "c": inner})
                        ctx.left -= 1
                        i = lit = close.end()
                        made = True
                if not made:
                    i = _STAR_RUN.match(s, j).end()  # whole run is literal
            else:
                if star_em and j + 1 < n and not s[j + 1].isspace():
                    close = _EM_CLOSE.search(s, j + 2)
                    if close is None:
                        star_em = False
                    else:
                        _add_text(nodes, s[lit:j])
                        inner = _inline(s[j + 1 : close.start()], depth + 1, ctx)
                        nodes.append({"t": "em", "c": inner})
                        ctx.left -= 1
                        i = lit = close.end()
                        made = True
                if not made:
                    i = j + 1
        else:  # `[` or `![`
            image = ch == "!"
            b = j + 1 if image else j  # index of `[`
            q = s.find("]", b + 1)
            if q == -1:
                bracket_dead = True
                continue
            if q + 1 >= n or s[q + 1] != "(":
                bracket_zone = q + 1  # every `[` up to q shares this `]`: all literal
                i = j + 1
                continue
            p = s.find(")", q + 2)
            if p == -1:
                bracket_dead = True
                continue
            url = s[q + 2 : p].strip()
            url = url.split(None, 1)[0] if url else ""
            if image:
                _add_text(nodes, s[lit:j])
                _add_text(nodes, s[b + 1 : q])
                ctx.left -= 1
            elif _safe_href(url):
                _add_text(nodes, s[lit:j])
                label = _inline(s[b + 1 : q], depth + 1, ctx)
                nodes.append({"t": "a", "href": url, "c": label})
                ctx.left -= 1
            else:
                _add_text(nodes, s[lit : p + 1])  # unsafe link: show the source as text
                ctx.left -= 1
            i = lit = p + 1
    _add_text(nodes, s[lit:])
    return nodes


def _blocks(text: str, ctx: _Ctx) -> list:
    """Split ``text`` into block nodes.

    Args:
        text: Normalized text with ``\\n`` line ends.
        ctx: Shared node budget.

    Returns:
        A list of block nodes.
    """
    lines = text.split("\n")
    out: list = []
    i, n = 0, len(lines)

    def starts_block(line: str) -> bool:
        return bool(
            _FENCE.match(line)
            or _HEADING.match(line)
            or _ULI.match(line)
            or _OLI.match(line)
            or _QUOTE.match(line)
        )

    while i < n:
        if ctx.left <= 0:  # budget spent: keep the rest as one paragraph of raw text
            out.append({"t": "p", "c": [{"t": "text", "c": "\n".join(lines[i:]).strip()}]})
            break
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        ctx.left -= 1
        fence = _FENCE.match(line)
        if fence:
            marker = fence.group(1)
            body: list = []
            i += 1
            while i < n:
                stripped = lines[i].strip()
                if len(stripped) >= len(marker) and not stripped.strip(marker[0]):
                    i += 1
                    break
                body.append(lines[i])
                i += 1
            content = "\n".join(body)
            out.append({"t": "pre", "c": [{"t": "text", "c": content}] if content else []})
            continue
        heading = _HEADING.match(line)
        if heading:
            out.append(
                {
                    "t": "h",
                    "level": len(heading.group(1)),
                    "c": _inline(heading.group(2).strip(), 0, ctx),
                }
            )
            i += 1
            continue
        item = _ULI.match(line) or _OLI.match(line)
        if item:
            kind = "ul" if _ULI.match(line) else "ol"
            pattern = _ULI if kind == "ul" else _OLI
            raw: list = []  # one list of source lines per li
            while i < n:
                m = pattern.match(lines[i])
                if m:
                    raw.append([m.group(1)])
                elif lines[i].strip() and lines[i][0] in " \t" and not starts_block(lines[i]):
                    raw[-1].append(lines[i].strip())  # continuation of the last item
                else:
                    break
                i += 1
            items = []
            for parts in raw:
                ctx.left -= 1
                items.append({"t": "li", "c": _inline("\n".join(parts), 0, ctx)})
            out.append({"t": kind, "c": items})
            continue
        quote = _QUOTE.match(line)
        if quote:
            parts = []
            while i < n and (m := _QUOTE.match(lines[i])):
                parts.append(m.group(1))
                i += 1
            out.append({"t": "blockquote", "c": _inline("\n".join(parts).strip(), 0, ctx)})
            continue
        parts = [line]
        i += 1
        while i < n and lines[i].strip() and not starts_block(lines[i]):
            parts.append(lines[i])
            i += 1
        out.append({"t": "p", "c": _inline("\n".join(parts).strip(), 0, ctx)})
    return out


def render(text: str) -> list[dict]:
    """Parse a markdown subset into a sanitized block tree.

    Args:
        text: Raw trace or step text. Any string is accepted.

    Returns:
        A list of block nodes (see the module docstring). Raw HTML stays as ``text`` nodes.
        Links pass only for ``http`` and ``https`` URLs with a host. Any other link is
        kept as its source text. Images become their alt text.

    Example:
        >>> render("a **b**")[0]["c"][1]["t"]
        'strong'
    """
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return _blocks(text, _Ctx())


def _leaf_text(nodes: list) -> str:
    """Concatenate the leaf strings of a tree in document order."""
    out: list = []
    stack = list(reversed(nodes))
    while stack:
        node = stack.pop()
        c = node.get("c")
        if isinstance(c, str):
            out.append(c)
        elif isinstance(c, list):
            stack.extend(reversed(c))
    return "".join(out)


def _mark_range(nodes: list, lo: int, hi: int, hid, pos: list) -> list:
    """Return ``nodes`` with characters ``lo`` to ``hi`` wrapped in mark nodes.

    Args:
        nodes: Sibling nodes. Not mutated.
        lo: Start offset in the flat text.
        hi: End offset (exclusive) in the flat text.
        hid: Highlight id stored on each mark.
        pos: One-item list holding the running flat-text offset.

    Returns:
        A new list. Leaves that straddle the range are split, so a quote that spans several
        nodes becomes several marks with the same id.
    """
    out = []
    for node in nodes:
        c = node.get("c")
        if isinstance(c, str):
            start, end = pos[0], pos[0] + len(c)
            pos[0] = end
            a, b = max(lo, start), min(hi, end)
            if a >= b:
                out.append(node)
                continue
            for piece, marked in (
                (c[: a - start], False),
                (c[a - start : b - start], True),
                (c[b - start :], False),
            ):
                if not piece:
                    continue
                leaf = dict(node, c=piece)
                out.append({"t": "mark", "id": hid, "c": [leaf]} if marked else leaf)
        elif isinstance(c, list):
            out.append(dict(node, c=_mark_range(c, lo, hi, hid, pos)))
        else:
            out.append(node)
    return out


def apply_highlights(tree: list[dict], step_text_highlights: list[dict]) -> list[dict]:
    """Wrap highlighted quotes in ``mark`` nodes.

    The step's plain text is the concatenation of every ``text`` and ``code`` leaf in
    document order, with no separator between blocks. That equals ``textContent`` of the
    DOM the client builds from the tree.

    Args:
        tree: Block tree from ``render``. Not mutated.
        step_text_highlights: Highlights for this step. Each is a dict with ``id``,
            ``quote`` and ``occurrence``. ``occurrence`` is the 0-based index of the match
            among non-overlapping matches of ``quote`` in the plain text.

    Returns:
        A new tree. Each matched quote is wrapped as ``{"t": "mark", "id": id, "c": [...]}``.
        A quote that no longer matches, an empty quote, or a bad occurrence is left out.
        Overlapping highlights nest.

    Example:
        >>> t = apply_highlights(render("a b"), [{"id": "h", "quote": "b", "occurrence": 0}])
        >>> t[0]["c"][1]["t"]
        'mark'
    """
    out = tree
    for h in step_text_highlights:
        quote, occ = h.get("quote"), h.get("occurrence", 0)
        if not isinstance(quote, str) or not quote:
            continue
        if not isinstance(occ, int) or isinstance(occ, bool) or occ < 0:
            continue
        flat = _leaf_text(out)
        at = -1
        for _ in range(occ + 1):
            at = flat.find(quote, at + len(quote) if at >= 0 else 0)
            if at < 0:
                break
        if at < 0:
            continue
        out = _mark_range(out, at, at + len(quote), h.get("id"), [0])
    return out
