"""Structure checks for evals/cases.json."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = ROOT / "evals" / "cases.json"
REQUIRED = ("id", "skill", "category", "prompt", "input", "requirements", "prohibitions")
MIN_CASES_PER_SKILL = 3  # spec decision D8

# Categories the design spec (section 9) lists for each skill. A case set may add more.
REQUIRED_CATEGORIES = {
    "start": {"routing", "ambiguity"},
    "generate-synthetic-data": {"gate", "method", "non-interactive"},
    "error-discovery": {"gate", "injection", "small N"},
    "build-review-interface": {"order", "config", "precondition", "no install"},
    "write-code-eval": {"proxy", "exact", "routing"},
    "write-judge-prompt": {"order", "leakage", "format"},
    "validate-evaluator": {"exit", "fresh test", "test below floor", "aggregate"},
    "eval-audit": {"completeness", "no invention", "hand-off"},
    "evaluate-rag": {"re-chunk", "gate", "hand-off"},
}
SKILLS = tuple(REQUIRED_CATEGORIES)


def load_doc() -> dict:
    """Return the parsed cases.json document.

    Returns:
        The top-level JSON object.
    """
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))


def load_cases() -> list[dict]:
    """Return the case list from cases.json.

    Returns:
        The parsed `cases` array.
    """
    return load_doc()["cases"]


def test_schema_version_and_cases_parse():
    doc = load_doc()
    assert doc["schema_version"] == 1
    assert doc["cases"]


def test_every_case_has_required_fields():
    for case in load_cases():
        for key in REQUIRED:
            assert case.get(key), f"{case.get('id', '?')}: missing {key}"


def test_text_fields_are_strings_and_lists_hold_strings():
    for case in load_cases():
        for key in ("id", "skill", "category", "prompt", "input"):
            assert isinstance(case[key], str), f"{case['id']}: {key} must be a string"
        for key in ("requirements", "prohibitions"):
            lines = case[key]
            assert isinstance(lines, list), f"{case['id']}: {key} must be a list"
            assert all(isinstance(x, str) and x.strip() for x in lines), case["id"]


def test_followup_is_optional_string():
    for case in load_cases():
        if "followup" in case:
            assert isinstance(case["followup"], str) and case["followup"], case["id"]


def test_no_legacy_mode_field():
    """The field is `skill`. `mode` clashes with labeling mode and custom layout."""
    for case in load_cases():
        assert "mode" not in case, f"{case['id']}: use `skill`, not `mode`"


def test_ids_are_unique():
    ids = [case["id"] for case in load_cases()]
    assert len(ids) == len(set(ids))


def test_every_skill_value_is_a_real_skill():
    skills_dir = ROOT / "skills"
    on_disk = {p.name for p in skills_dir.iterdir() if p.is_dir()} if skills_dir.is_dir() else set()
    for case in load_cases():
        assert case["skill"] in SKILLS, f"{case['id']}: unknown skill {case['skill']}"
        if on_disk:
            assert case["skill"] in on_disk, f"{case['id']}: no folder for {case['skill']}"


def test_every_skill_has_at_least_three_cases():
    counts = {skill: 0 for skill in SKILLS}
    for case in load_cases():
        counts[case["skill"]] += 1
    short = {s: n for s, n in counts.items() if n < MIN_CASES_PER_SKILL}
    assert not short, f"skills with fewer than {MIN_CASES_PER_SKILL} cases: {short}"


def test_spec_categories_are_covered():
    seen: dict[str, set[str]] = {skill: set() for skill in SKILLS}
    for case in load_cases():
        seen[case["skill"]].add(case["category"])
    for skill, wanted in REQUIRED_CATEGORIES.items():
        missing = wanted - seen[skill]
        assert not missing, f"{skill}: missing categories {sorted(missing)}"


def test_no_em_dash_in_cases():
    assert chr(0x2014) not in CASES_PATH.read_text(encoding="utf-8")
