"""Structure, notice, constant, and hygiene checks for the evals-kit plugin files.

The tests read whatever skill, reference, and agent files exist, so they run while the plugin is
still being written. Per-file checks pass on a file that does not exist yet and fail as soon as
the file exists and breaks a rule. `test_expected_files_exist` is the completeness check. It
fails until every file that `UPSTREAM.md` lists as non-dropped exists.
"""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
SKILLS_DIR = ROOT / "skills"
AGENTS_DIR = ROOT / "agents"
UPSTREAM_MD = ROOT / "UPSTREAM.md"
CONSTANTS_MD = ROOT / "references" / "course-constants.md"

SKILLS = (
    "start",
    "generate-synthetic-data",
    "error-discovery",
    "build-review-interface",
    "write-code-eval",
    "write-judge-prompt",
    "validate-evaluator",
    "eval-audit",
    "evaluate-rag",
)
ROUTER = "start"
MAX_SKILL_LINES = 500  # Anthropic skill guidance (spec AB:21)
TOC_LINE_LIMIT = 100  # references longer than this need a table of contents (spec AB:25)
MAX_DESCRIPTION = 1024
MAX_NAME = 64
RESERVED_WORDS = ("anthropic", "claude")
LICENSE_SHA256 = "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4"
UPSTREAM_PIN = "80d5f7b"
UPSTREAM_AUTHORS = "Shreya Shankar and Hamel Husain"
UPSTREAM_URL = "github.com/ai-evals-course/evals-skills"
KINDS = {"derived", "copied", "new", "dropped"}
NOTICE_WINDOW = 15  # the change notice must sit within this many body lines of the top
SHARED_REFERENCE = "course-constants.md"
REQUIRED_CONSTANTS = (
    "LABELS_TARGET_PER_CLASS",
    "LABELS_MIN_PER_CLASS",
    "REALISM_MIN",
    "TPR_TNR_FLOOR",
    "SATURATION_K",
    "BOOTSTRAP_N",
)
AGENT_FIELDS = {
    "name",
    "description",
    "tools",
    "disallowedTools",
    "model",
    "effort",
    "maxTurns",
    "skills",
    "memory",
    "background",
    "isolation",
    "color",
}
COMPONENT_KEYS = {"skills", "agents", "commands", "hooks", "mcpServers", "monitors", "lspServers"}
EM_DASH = chr(0x2014)
TEXT_SUFFIXES = {".md", ".py", ".js", ".css", ".html", ".json", ".toml", ".yml", ".yaml", ".txt"}
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", "node_modules", ".git"}
CDN_HOSTS = (
    "cdn.jsdelivr.net",
    "cdnjs.cloudflare.com",
    "unpkg.com",
    "cdn.tailwindcss.com",
    "code.jquery.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
)
# Upstream files at the pin. UPSTREAM.md must list every one of them.
UPSTREAM_FILES = (
    [
        ".agents/plugins/marketplace.json",
        ".claude-plugin/marketplace.json",
        ".claude-plugin/plugin.json",
        ".codex-plugin/plugin.json",
        "LICENSE",
        "README.md",
        "workflow.png",
        "skills/error-discovery/review-loop.md",
    ]
    + [f"skills/{n}/SKILL.md" for n in SKILLS if n != ROUTER]
    + ["skills/evals-start/SKILL.md"]
    + [
        f"skills/{n}/agents/openai.yaml"
        for n in (
            "evals-start",
            "generate-synthetic-data",
            "error-discovery",
            "build-review-interface",
            "write-code-eval",
            "write-judge-prompt",
            "validate-evaluator",
            "eval-audit",
            "evaluate-rag",
        )
    ]
)
NOTICE_RE = re.compile(
    r"^> Derived from ai-evals-course/evals-skills@"
    + UPSTREAM_PIN
    + r", `([^`]+)` \(Apache-2\.0\)\. "
    r"Modified: .+\. Modified by Christopher Bischoff\. See NOTICE\.md\.$",
    re.MULTILINE,
)
PATH_RE = re.compile(
    r"(?<![\w/.\-$])((?:\$\{CLAUDE_PLUGIN_ROOT\}/)?(?:[\w.\-]+/)+[\w.\-]+\.(?:md|py|js|css|html))"
    r"(?![\w\-])"
)


# ---------------------------------------------------------------- helpers


def read(path: Path) -> str:
    """Return the UTF-8 text of a file.

    Args:
        path: File to read.

    Returns:
        The file text.
    """
    return path.read_text(encoding="utf-8")


def parse_frontmatter(text: str) -> tuple[dict[str, str] | None, list[str]]:
    """Split a Markdown file into frontmatter fields and body lines.

    Only flat `key: value` lines are read. An indented line continues the previous value.
    A value in matching quotes loses the quotes.

    Args:
        text: Full file text.

    Returns:
        A pair of the field dict and the body lines. The dict is None when the file has no
        closed frontmatter block or a line is not `key: value`. The body is the whole file then.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, lines
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return None, lines
    fields: dict[str, str] = {}
    key = None
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0] in " \t" and key:
            fields[key] += " " + raw.strip()
            continue
        match = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", raw)
        if not match:
            return None, lines
        key, value = match.group(1), match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].replace('\\"', '"')
        fields[key] = value
    return fields, lines[end + 1 :]


def skill_files() -> list[Path]:
    """Return the SKILL.md files that exist for the nine expected skills.

    Returns:
        Sorted paths, possibly empty.
    """
    return [p for n in SKILLS if (p := SKILLS_DIR / n / "SKILL.md").is_file()]


def reference_files() -> list[Path]:
    """Return every Markdown file under a `references/` folder, plugin-level and per skill.

    Returns:
        Sorted paths, possibly empty. README files are not included.
    """
    found = list((ROOT / "references").glob("*.md")) if (ROOT / "references").is_dir() else []
    if SKILLS_DIR.is_dir():
        found += list(SKILLS_DIR.glob("*/references/*.md"))
    return sorted(p for p in found if p.name != "README.md")


def upstream_rows() -> list[dict[str, str]]:
    """Parse the file table of UPSTREAM.md.

    A row has four cells (upstream path, plugin path, kind, change) and a known kind. Backticks
    are stripped from the paths. A dash means no path.

    Returns:
        One dict per row with keys `upstream`, `ours`, `kind`, and `change`.
    """
    rows = []
    for line in read(UPSTREAM_MD).splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4 or cells[2].lower() not in KINDS:
            continue
        upstream, ours = (c.strip("`").strip() for c in cells[:2])
        rows.append(
            {
                "upstream": "" if upstream == "-" else upstream,
                "ours": "" if ours == "-" else ours,
                "kind": cells[2].lower(),
                "change": cells[3],
            }
        )
    return rows


def parse_constants() -> dict[str, float]:
    """Read the constants table of references/course-constants.md.

    Column 1 holds the name in backticks. The first number in column 2 is the value.

    Returns:
        A map from constant name to numeric value.
    """
    out: dict[str, float] = {}
    for line in read(CONSTANTS_MD).splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        name = re.fullmatch(r"`([A-Z][A-Z0-9_]+)`", cells[0])
        number = re.search(r"\d+(?:\.\d+)?", cells[1]) if len(cells) > 1 else None
        if name and number:
            out[name.group(1)] = float(number.group())
    return out


def script_constants() -> dict[str, list[tuple[Path, float]]]:
    """Find top-level numeric constant assignments in the plugin scripts.

    Returns:
        A map from constant name to every (script, value) pair that assigns it.
    """
    pattern = re.compile(
        r"^([A-Z][A-Z0-9_]+)\s*(?::\s*\w+\s*)?=\s*(\d+(?:\.\d+)?)\s*(?:#.*)?$", re.MULTILINE
    )
    found: dict[str, list[tuple[Path, float]]] = {}
    for script in sorted(SKILLS_DIR.glob("*/scripts/*.py")) if SKILLS_DIR.is_dir() else []:
        for name, value in pattern.findall(read(script)):
            found.setdefault(name, []).append((script, float(value)))
    return found


def text_files() -> list[Path]:
    """Return every plugin text file except LICENSE and cache folders.

    Returns:
        Sorted paths.
    """
    return sorted(
        p
        for p in ROOT.rglob("*")
        if p.is_file()
        and p.name != "LICENSE"
        and p.suffix in TEXT_SUFFIXES
        and not SKIP_DIRS & set(p.relative_to(ROOT).parts)
    )


# ---------------------------------------------------------------- manifest and docs


def test_plugin_json_shape():
    data = json.loads(read(ROOT / ".claude-plugin" / "plugin.json"))
    assert data["name"] == "evals-kit"
    assert re.fullmatch(r"\d+\.\d+\.\d+", data["version"])
    assert data["license"] == "Apache-2.0"
    assert data["author"] == {"name": "Christopher Bischoff"}
    assert data["description"]
    assert not COMPONENT_KEYS & set(data), "plugin.json declares component keys"


def test_marketplace_entry_has_no_version_pin():
    market = json.loads(read(REPO / ".claude-plugin" / "marketplace.json"))
    entries = [p for p in market["plugins"] if p["name"] == "evals-kit"]
    assert len(entries) == 1
    assert entries[0]["source"] == "./plugins/evals-kit"
    assert "version" not in entries[0]


def test_license_is_the_pinned_upstream_copy():
    assert hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest() == LICENSE_SHA256


def test_notice_credits_upstream():
    text = read(ROOT / "NOTICE.md")
    for needle in (UPSTREAM_PIN, UPSTREAM_AUTHORS, UPSTREAM_URL, "Apache-2.0"):
        assert needle in text, f"NOTICE.md lacks {needle}"


def test_notice_lists_every_derived_file():
    text = read(ROOT / "NOTICE.md")
    for row in upstream_rows():
        if row["kind"] == "derived":
            assert f"`{row['ours']}`" in text, f"NOTICE.md lacks {row['ours']}"


def test_readme_credits_and_licenses():
    text = read(ROOT / "README.md")
    assert UPSTREAM_AUTHORS in text
    assert "adapted from" in text.lower()
    assert "Apache-2.0" in text and "MIT" in text
    assert "depth-scanner" in text


def test_claude_md_stays_under_200_lines():
    assert len(read(ROOT / "CLAUDE.md").splitlines()) < 200


def test_changelog_has_first_entry():
    assert re.search(r"^## 0\.1\.0 - \d{4}-\d{2}-\d{2}$", read(ROOT / "CHANGELOG.md"), re.M)


# ---------------------------------------------------------------- UPSTREAM.md


def test_upstream_table_lists_every_upstream_file():
    listed = {r["upstream"] for r in upstream_rows() if r["upstream"]}
    missing = sorted(set(UPSTREAM_FILES) - listed)
    assert not missing, f"UPSTREAM.md lacks upstream files: {missing}"


def test_upstream_rows_are_consistent():
    rows = upstream_rows()
    assert rows, "no parsable rows in UPSTREAM.md"
    for row in rows:
        kind = row["kind"]
        if kind == "dropped":
            assert row["upstream"] and not row["ours"], row
        elif kind == "new":
            assert row["ours"], row
        else:
            assert row["upstream"] and row["ours"], row
    ours = [r["ours"] for r in rows if r["ours"]]
    assert len(ours) == len(set(ours)), "a plugin path appears in two rows"


def test_upstream_maps_the_nine_skills():
    pairs = {(r["upstream"], r["ours"]) for r in upstream_rows() if r["kind"] == "derived"}
    for skill in SKILLS:
        upstream = "evals-start" if skill == ROUTER else skill
        assert (f"skills/{upstream}/SKILL.md", f"skills/{skill}/SKILL.md") in pairs, skill


def test_upstream_has_deviation_section():
    text = read(UPSTREAM_MD)
    assert re.search(r"^## Intentional deviations$", text, re.M)
    assert "ADV:" in text


def test_expected_files_exist():
    """Completeness check. Fails until every non-dropped file in UPSTREAM.md exists."""
    missing = [r["ours"] for r in upstream_rows() if r["ours"] and not (ROOT / r["ours"]).exists()]
    assert not missing, f"listed files not written yet: {missing}"


def test_derived_files_carry_the_change_notice():
    for row in upstream_rows():
        if row["kind"] != "derived" or not (ROOT / row["ours"]).is_file():
            continue
        _, body = parse_frontmatter(read(ROOT / row["ours"]))
        window = "\n".join(body[:NOTICE_WINDOW])
        match = NOTICE_RE.search(window)
        assert match, f"{row['ours']}: missing the 4(b) change notice near the top of the body"
        assert row["upstream"] in match.group(1), (
            f"{row['ours']}: notice names {match.group(1)}, UPSTREAM.md says {row['upstream']}"
        )


# ---------------------------------------------------------------- skills


def test_no_unexpected_skill_folders():
    if SKILLS_DIR.is_dir():
        extra = {p.name for p in SKILLS_DIR.iterdir() if p.is_dir()} - set(SKILLS)
        assert not extra, f"unexpected skill folders: {sorted(extra)}"


def test_every_skill_folder_has_a_skill_file_and_readme():
    """Completeness check for the nine skills."""
    for name in SKILLS:
        assert (SKILLS_DIR / name / "SKILL.md").is_file(), f"{name}: no SKILL.md"
        assert (SKILLS_DIR / name / "README.md").is_file(), f"{name}: no README.md"


def test_frontmatter_parses_and_name_matches_folder():
    for path in skill_files():
        fields, _ = parse_frontmatter(read(path))
        assert fields is not None, f"{path}: frontmatter does not parse"
        name = fields.get("name", "")
        assert name == path.parent.name, f"{path}: name {name!r} differs from folder"
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name), f"{path}: name is not kebab-case"
        assert len(name) <= MAX_NAME, f"{path}: name too long"
        assert not any(w in name for w in RESERVED_WORDS), f"{path}: reserved word in name"


def test_descriptions_are_short_plain_and_third_person():
    person = re.compile(r"\b(?:[Yy]ou|[Yy]our|[Ww]e|I)\b")
    for path in skill_files():
        fields, _ = parse_frontmatter(read(path))
        assert fields is not None, path
        desc = fields.get("description", "")
        assert desc, f"{path}: no description"
        assert len(desc) <= MAX_DESCRIPTION, f"{path}: description over {MAX_DESCRIPTION}"
        assert not re.search(r"</?[A-Za-z][^>]*>", desc), f"{path}: XML tag in description"
        assert not person.search(desc), f"{path}: first or second person in description"


def test_only_the_router_disables_model_invocation():
    for path in skill_files():
        fields, _ = parse_frontmatter(read(path))
        assert fields is not None, path
        flag = fields.get("disable-model-invocation", "false").lower()
        if path.parent.name == ROUTER:
            assert flag == "true", f"{path}: the router must be user-invoked"
        else:
            assert flag != "true", f"{path}: only {ROUTER} disables model invocation"


def test_skill_files_stay_under_the_line_limit():
    for path in skill_files():
        count = len(read(path).splitlines())
        assert count < MAX_SKILL_LINES, f"{path}: {count} lines"


def test_skill_paths_exist():
    for path in skill_files():
        # The change notice names an upstream path, not a plugin path.
        body = "\n".join(
            line for line in read(path).splitlines() if not line.startswith("> Derived from")
        )
        for token in sorted(set(PATH_RE.findall(body))):
            if token.startswith("evals/") or "*" in token:
                continue
            if token.startswith("${CLAUDE_PLUGIN_ROOT}/"):
                candidates = [ROOT / token.removeprefix("${CLAUDE_PLUGIN_ROOT}/")]
            else:
                candidates = [path.parent / token, ROOT / token]
            assert any(c.exists() for c in candidates), f"{path}: path does not exist: {token}"


# ---------------------------------------------------------------- references


def test_references_are_one_level_deep():
    for path in reference_files():
        text = read(path)
        names = set(re.findall(r"references/([\w.\-]+\.md)", text))
        for target in re.findall(r"\]\(([^)#\s]+\.md)", text):
            if "://" not in target and Path(target).parent.name == "references":
                names.add(Path(target).name)
        names -= {SHARED_REFERENCE, path.name}
        assert not names, f"{path}: links to other references {sorted(names)}"


def test_long_references_have_a_table_of_contents():
    toc = re.compile(r"^#{1,6}\s+(?:table of contents|contents)\s*$", re.IGNORECASE | re.MULTILINE)
    for path in reference_files():
        lines = read(path).splitlines()
        if len(lines) > TOC_LINE_LIMIT:
            assert toc.search("\n".join(lines)), f"{path}: {len(lines)} lines and no contents"


# ---------------------------------------------------------------- agents


def test_agents_folder_holds_only_the_depth_scanner():
    if AGENTS_DIR.is_dir():
        names = sorted(p.name for p in AGENTS_DIR.iterdir())
        assert set(names) <= {"depth-scanner.md"}, f"unexpected files in agents/: {names}"


def test_depth_scanner_frontmatter():
    path = AGENTS_DIR / "depth-scanner.md"
    if not path.is_file():
        return
    fields, _ = parse_frontmatter(read(path))
    assert fields is not None, "depth-scanner.md frontmatter does not parse"
    assert set(fields) <= AGENT_FIELDS, f"unsupported fields: {sorted(set(fields) - AGENT_FIELDS)}"
    assert fields.get("name") == "depth-scanner"
    assert fields.get("description")
    tools = [t.strip() for t in fields.get("tools", "").strip("[]").split(",") if t.strip()]
    assert [t.strip("\"'") for t in tools] == ["Read"], "depth-scanner must have Read only"
    assert fields.get("background", "").lower() == "true"
    assert fields.get("model") == "sonnet"


def test_depth_scanner_exists():
    """Completeness check for the agent."""
    assert (AGENTS_DIR / "depth-scanner.md").is_file()


# ---------------------------------------------------------------- constants


def test_constants_file_has_the_required_constants():
    if not CONSTANTS_MD.is_file():
        return
    constants = parse_constants()
    missing = [n for n in REQUIRED_CONSTANTS if n not in constants]
    assert not missing, f"course-constants.md lacks {missing}"


def test_script_constants_agree_with_the_constants_file():
    if not CONSTANTS_MD.is_file():
        return
    constants = parse_constants()
    for name, assignments in script_constants().items():
        if name not in constants:
            continue
        for script, value in assignments:
            assert value == constants[name], (
                f"{script}: {name} = {value}, course-constants.md says {constants[name]}"
            )


# ---------------------------------------------------------------- hygiene


def test_no_em_dash_in_any_plugin_file():
    for path in text_files():
        assert EM_DASH not in read(path), f"{path.relative_to(ROOT)}: contains an em dash"


def test_no_other_platform_files():
    assert not list(ROOT.rglob("openai.yaml")), "agents/openai.yaml files are out of scope"
    assert not (ROOT / ".codex-plugin").exists()
    assert not (ROOT / ".agents").exists()


def test_no_cdn_host_and_no_package_install_in_skills_or_assets():
    """A skill may state the ban ("Never run pip install") but never instruct an install."""
    install = re.compile(r"\b(?:pip3?|npm)\s+(?:install|i)\b")
    ban = re.compile(r"\b(?:never|not|no)\b", re.IGNORECASE)
    scanned = [p for p in text_files() if p.relative_to(ROOT).parts[0] in {"skills", "agents"}]
    for path in scanned:
        text = read(path)
        for host in CDN_HOSTS:
            assert host not in text, f"{path.relative_to(ROOT)}: CDN host {host}"
        for number, line in enumerate(text.splitlines(), 1):
            if install.search(line) and not ban.search(line):
                raise AssertionError(f"{path.relative_to(ROOT)}:{number}: package install command")
