"""Tests for render.py: markdown subset to a sanitized block tree."""

import random
import string
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "error-discovery" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import render  # noqa: E402

# Allowlisted node names. "mark" appears only after apply_highlights.
BLOCK_TAGS = {"p", "h", "ul", "ol", "li", "pre", "blockquote"}
INLINE_TAGS = {"text", "code", "strong", "em", "a"}
ALLOWED = BLOCK_TAGS | INLINE_TAGS

FUZZ_CASES = 1000  # spec section 9: 1,000 seeded random strings
HOSTILE_BYTES = 5 * 1024 * 1024  # spec section 9: 5 MB hostile input
HOSTILE_LIMIT_S = 10  # spec section 9: fails past 10 s


def walk(nodes):
    """Yield every node in a tree, depth first."""
    for node in nodes:
        yield node
        if isinstance(node.get("c"), list):
            yield from walk(node["c"])


def flat_text(nodes):
    """Concatenate the leaf strings of a tree in document order."""
    return "".join(n["c"] for n in walk(nodes) if isinstance(n.get("c"), str))


def tags(nodes):
    return {n["t"] for n in walk(nodes)}


def only_inline(text):
    """Render one paragraph and return its inline nodes."""
    tree = render.render(text)
    assert len(tree) == 1 and tree[0]["t"] == "p"
    return tree[0]["c"]


# --- sanitization (spec section 9) -----------------------------------------


def test_script_tag_is_text():
    nodes = only_inline("<script>alert(1)</script>")
    assert nodes == [{"t": "text", "c": "<script>alert(1)</script>"}]


def test_img_onerror_is_text():
    nodes = only_inline("<img src=x onerror=alert(1)>")
    assert tags([{"t": "p", "c": nodes}]) == {"p", "text"}
    assert flat_text(nodes) == "<img src=x onerror=alert(1)>"


def test_javascript_link_is_plain_text():
    nodes = only_inline("[x](javascript:alert(1))")
    assert "a" not in tags([{"t": "p", "c": nodes}])
    assert "javascript:alert(1)" in flat_text(nodes)


def test_javascript_link_with_control_chars_is_plain_text():
    nodes = only_inline("[x](java\tscript:alert(1))")
    assert "a" not in tags([{"t": "p", "c": nodes}])
    nodes = only_inline("[x](  JaVaScRiPt:alert(1))")
    assert "a" not in tags([{"t": "p", "c": nodes}])


def test_data_link_is_plain_text():
    nodes = only_inline("[x](data:text/html,<script>alert(1)</script>)")
    assert "a" not in tags([{"t": "p", "c": nodes}])


def test_https_link_stays_link():
    nodes = only_inline("[x](https://a.example)")
    assert nodes == [{"t": "a", "href": "https://a.example", "c": [{"t": "text", "c": "x"}]}]


def test_http_link_stays_link():
    nodes = only_inline("see [x](http://a.example/p?q=1) now")
    assert [n["t"] for n in nodes] == ["text", "a", "text"]
    assert nodes[1]["href"] == "http://a.example/p?q=1"


def test_image_becomes_alt_text():
    nodes = only_inline("![a cat](https://a.example/cat.png)")
    assert nodes == [{"t": "text", "c": "a cat"}]


def test_image_with_javascript_url_becomes_alt_text():
    nodes = only_inline("![alt](javascript:void)")
    assert nodes == [{"t": "text", "c": "alt"}]


def test_fuzz_tags_stay_in_allowlist():
    rng = random.Random(1234)
    alphabet = string.ascii_letters + string.digits + " \n\t*_`[]()!#>-+.<>/\\\"'=:&;"
    for _ in range(FUZZ_CASES):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 200)))
        assert tags(render.render(text)) <= ALLOWED, repr(text)


def test_fuzz_never_loses_text_to_html():
    # Every '<' in the input survives into some text or code leaf.
    rng = random.Random(99)
    for _ in range(100):
        text = "".join(rng.choice("ab <>*`[]()") for _ in range(rng.randint(1, 80)))
        assert flat_text(render.render(text)).count("<") == text.count("<")


# --- blocks and inline ------------------------------------------------------


def test_empty_input():
    assert render.render("") == []
    assert render.render("\n\n  \n") == []


def test_paragraphs_split_on_blank_line():
    tree = render.render("one\ntwo\n\nthree")
    assert [b["t"] for b in tree] == ["p", "p"]
    assert flat_text([tree[0]]) == "one\ntwo"


def test_heading_has_level():
    tree = render.render("## Title")
    assert tree == [{"t": "h", "level": 2, "c": [{"t": "text", "c": "Title"}]}]


def test_seven_hashes_is_not_a_heading():
    assert render.render("####### x")[0]["t"] == "p"


def test_unordered_list():
    tree = render.render("- a\n- b\n* c")
    assert len(tree) == 1 and tree[0]["t"] == "ul"
    assert [li["t"] for li in tree[0]["c"]] == ["li", "li", "li"]
    assert flat_text(tree) == "abc"


def test_ordered_list():
    tree = render.render("1. a\n2) b")
    assert tree[0]["t"] == "ol"
    assert flat_text(tree) == "ab"


def test_fenced_code_is_literal():
    tree = render.render("```py\n**not bold** <b>\n```\nafter")
    assert tree[0] == {"t": "pre", "c": [{"t": "text", "c": "**not bold** <b>"}]}
    assert tree[1]["t"] == "p"


def test_unclosed_fence_runs_to_end():
    tree = render.render("```\nx\ny")
    assert tree == [{"t": "pre", "c": [{"t": "text", "c": "x\ny"}]}]


def test_blockquote():
    tree = render.render("> quoted *em*\n> more")
    assert tree[0]["t"] == "blockquote"
    assert "em" in tags(tree)


def test_inline_styles():
    nodes = only_inline("a **b** *c* `d`")
    assert [n["t"] for n in nodes] == ["text", "strong", "text", "em", "text", "code"]
    assert nodes[1]["c"] == [{"t": "text", "c": "b"}]
    assert nodes[5]["c"] == "d"


def test_code_span_is_literal():
    nodes = only_inline("`**x** <b>`")
    assert nodes == [{"t": "code", "c": "**x** <b>"}]


def test_snake_case_and_math_stay_text():
    assert only_inline("my_var_name and 2 * 3 * 4") == [
        {"t": "text", "c": "my_var_name and 2 * 3 * 4"}
    ]


def test_unmatched_delimiters_are_text():
    assert flat_text(only_inline("**open [x `y")) == "**open [x `y"


def test_adjacent_text_is_merged():
    assert len(only_inline("a * b ** c [ d")) == 1


def test_render_does_not_raise_on_odd_input():
    for text in ["\x00", "\r\n- a\r\n", "[", "](", "![", "```", ">", "#", "1."]:
        render.render(text)


# --- hostile input (spec section 9) -----------------------------------------


def _timed(text):
    start = time.monotonic()
    tree = render.render(text)
    elapsed = time.monotonic() - start
    assert elapsed < HOSTILE_LIMIT_S, elapsed
    return tree


def test_hostile_nested_strong_and_brackets():
    _timed(("**[" * (HOSTILE_BYTES // 3)))


def test_hostile_openers_then_closers():
    n = HOSTILE_BYTES // 4
    _timed("**" * n + "[" * (n // 2) + "](x)" * (n // 8))


def test_hostile_only_brackets():
    _timed("[" * HOSTILE_BYTES)


def test_hostile_only_stars_and_backticks():
    _timed("*" * HOSTILE_BYTES)
    _timed("`" * HOSTILE_BYTES)


def test_hostile_unclosed_link_openers():
    _timed("[a](" * (HOSTILE_BYTES // 4))


def test_hostile_many_lines():
    _timed("- **a\n" * (HOSTILE_BYTES // 6))


# --- apply_highlights -------------------------------------------------------


def hl(id_, quote, occurrence=0):
    return {"id": id_, "quote": quote, "occurrence": occurrence}


def marks(tree):
    return [n for n in walk(tree) if n["t"] == "mark"]


def test_highlight_wraps_quote():
    tree = render.render("the quick brown fox")
    out = render.apply_highlights(tree, [hl("h1", "quick")])
    assert flat_text(out) == "the quick brown fox"
    (m,) = marks(out)
    assert m["id"] == "h1" and flat_text([m]) == "quick"


def test_highlight_does_not_mutate_input():
    tree = render.render("alpha beta")
    snapshot = repr(tree)
    render.apply_highlights(tree, [hl("h1", "beta")])
    assert repr(tree) == snapshot


def test_highlight_occurrence_selects_nth_match():
    tree = render.render("cat dog cat dog cat")
    out = render.apply_highlights(tree, [hl("h", "cat", 1)])
    (m,) = marks(out)
    assert flat_text(out) == "cat dog cat dog cat"
    # Only the second "cat" is marked, so the leaf before the mark is "cat dog ".
    assert out[0]["c"][0] == {"t": "text", "c": "cat dog "}
    assert flat_text([m]) == "cat"


def test_highlight_unmatched_quote_is_left_out():
    tree = render.render("hello world")
    out = render.apply_highlights(tree, [hl("h", "absent"), hl("h2", "hello", 5)])
    assert marks(out) == []
    assert out == tree


def test_highlight_empty_quote_ignored():
    tree = render.render("hello")
    assert marks(render.apply_highlights(tree, [hl("h", "")])) == []


def test_highlight_across_inline_nodes():
    tree = render.render("ab **cd** ef")
    out = render.apply_highlights(tree, [hl("h", "b cd e")])
    assert flat_text(out) == "ab cd ef"
    ms = marks(out)
    assert len(ms) == 3 and {m["id"] for m in ms} == {"h"}
    assert "".join(flat_text([m]) for m in ms) == "b cd e"


def test_highlight_inside_code_keeps_code_node():
    tree = render.render("run `make test` now")
    out = render.apply_highlights(tree, [hl("h", "ke te")])
    (m,) = marks(out)
    assert m["c"] == [{"t": "code", "c": "ke te"}]
    assert flat_text(out) == "run make test now"


def test_highlight_across_blocks_uses_concatenated_text():
    tree = render.render("one\n\ntwo")
    out = render.apply_highlights(tree, [hl("h", "etw")])
    assert flat_text(out) == "onetwo"
    assert len(marks(out)) == 2


def test_overlapping_highlights_both_apply():
    tree = render.render("abcdef")
    out = render.apply_highlights(tree, [hl("a", "abcd"), hl("b", "cdef")])
    assert flat_text(out) == "abcdef"
    assert {m["id"] for m in marks(out)} == {"a", "b"}


def test_highlights_do_not_break_allowlist():
    tree = render.render("# T\n\n- a **b**\n\n```\ncode\n```")
    out = render.apply_highlights(tree, [hl("h", "b"), hl("i", "cod")])
    assert tags(out) <= ALLOWED | {"mark"}
