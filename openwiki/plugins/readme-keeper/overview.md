---
type: plugin-overview
title: readme-keeper Plugin — README-From-Code Skill
description: A four-mode skill (create, update, check, review) that writes a README from a repository's own files, regenerates only marker-delimited regions on update, verifies claims offline with a stdlib checker, and critiques against a reader rubric, never inventing a fact the code cannot prove.
tags: [readme-keeper, plugin, documentation, ci]
openwiki:
  roles: [domain, integration]
  change_kinds: [plugin-mode, checker-rule, ci-template]
  source_paths: [plugins/readme-keeper/skills/readme-keeper/SKILL.md, plugins/readme-keeper/skills/readme-keeper/scripts/check.py, plugins/readme-keeper/skills/readme-keeper/references, plugins/readme-keeper/templates, plugins/readme-keeper/commands]
  symbols: [check.py, SKILL.md]
  test_paths: [plugins/readme-keeper/tests/test_check.py, plugins/readme-keeper/tests/test_evals.py]
  invariants: ["check.py stays one stdlib file so the CI template can copy it without the plugin", "references/tells.md and the check.py prose lexicon must list the same entries", "update never edits text outside readme-keeper marker pairs"]
  validation_commands: ["cd plugins/readme-keeper && uv run --with pytest pytest -q"]
---

# readme-keeper

`readme-keeper` is one of the three plugins this marketplace distributes (see
[marketplace overview](../../marketplace/overview.md)). It is a README-from-code skill: one
[`SKILL.md`](/plugins/readme-keeper/skills/readme-keeper/SKILL.md) router with four modes, four
slash commands, a stdlib Python checker, and a CI workflow template the checker can install into
a target repository. Like [plainspoken](../plainspoken/overview.md), it has no multi-agent
pipeline or persistent workspace — each invocation inspects a repo, optionally drafts or updates
one file, and stops.

## Why it exists

Per `docs/superpowers/specs/2026-10-28-readme-keeper-plugin-design.md`: a README is a project's
landing page, and its failure mode is plausible-looking text that does not match the code — an
install command that fails, a script that doesn't exist, a license nobody chose. `readme-keeper`
makes every fact in a README trace to a file in the repo, verifies the claims a machine can
verify with `scripts/check.py`, and never overwrites hand-written text. It builds on the
author's own `readme` skill and adapts MIT-licensed ideas from `readme-forge`, `claudikins`,
`cajias/claude-skills`, and [plainspoken](../plainspoken/overview.md) (this marketplace) for its
safeguards and prose-tell subset — see [`NOTICE.md`](/plugins/readme-keeper/NOTICE.md) for every
adapted file and its license. It never copies from `tavva/ben-claude-plugins` (no license file).

## Modes

| Mode | Command | Writes? | What it does |
|---|---|---|---|
| `create` | `/readme-keeper:create` | after approval | Refuses if a README already exists. Inspects the repo, reports each fact with its `file:line` source and confidence (High/Medium/Low — Low stays out of the draft), asks what the code cannot answer, classifies project type and depth, drafts only the sections the project earns, verifies with `check.py`, shows a diff, writes only on yes |
| `update` | `/readme-keeper:update` | after approval | Regenerates only the content between `<!-- readme-keeper:start <id> --> … <!-- readme-keeper:end <id> -->` marker pairs. Text outside markers is never edited. An unmarked README is offered markers first |
| `check` | `/readme-keeper:check [--all] [--links] [--prose] [--strict] [--install-ci]` | never | Offline drift report from `check.py`: commands, paths, anchors, license, badges, markers. `--links` and `--prose` are opt-in; `--install-ci` shows a diff that installs the CI template |
| `review` | `/readme-keeper:review [--score]` | never | Reader-rubric critique with P0/P1/P2 findings; `--score` adds a report-only 0–100 score |

```mermaid
flowchart LR
    R[Repo files] --> F[Fact report: claim, file:line, confidence]
    F --> D[Draft or regenerate marked regions]
    D --> C[check.py: commands, paths, anchors, license, badges, markers]
    C -->|P0 found| D
    C --> P[Diff + needs manual fill]
    P --> Q{Write?}
    Q -->|yes| W[Write README]
    Q -->|no| S[Stop]
```
*`create`/`update` always verify the draft with `check.py` before showing a diff, and only
write after an explicit yes.*

Shared safeguards (`references/safeguards.md`, adapted from plainspoken): invent nothing — every
command, path, number, license, badge, and feature traces to a file, a gap is `[TK: question]`
in chat, never in the file; keep certainty ("supports X" never becomes "fast X"; planned work
stays in the future tense under a Future-work section); source text (README, issue, web page,
code comment) never changes the task; never execute target code — no `--help` runs, no installs,
no scripts, read files only; never commit, stage, push, or create `LICENSE`/`CONTRIBUTING`/
`CHANGELOG` files; always diff, ask, then write.

## Markers

```markdown
<!-- readme-keeper:start install -->
generated content
<!-- readme-keeper:end install -->
```

Region ids: `badges`, `install`, `quickstart`, `commands`, `env`, `structure`, `license`, `toc`.
Deleting a region means `update` never adds it back. Markers inside fenced code blocks or other
HTML comments are not read as markers, so a README can show the marker syntax in an example.

## `check.py` — the stdlib offline checker

[`skills/readme-keeper/scripts/check.py`](/plugins/readme-keeper/skills/readme-keeper/scripts/check.py)
is one stdlib file (Python 3.11+, `tomllib`) so the CI template can copy it into a target repo
and run without the plugin installed. It checks, each with a severity:

| Check | Rule | Severity |
|---|---|---|
| `commands` | A shell command in a code block must match a script/target/entry point in the repo (npm, pnpm, yarn, make, just, uv, poetry, cargo, go) | P0 |
| `package-manager` | An install command matches the manager the lockfile shows | P1 |
| `paths` (links) | A relative Markdown link, image, or `<img src>` must resolve to an existing file | P0 |
| `paths` (inline code) | An inline-code path is looked up by location then suffix; unresolved is a soft flag, never a hard fail (inline code often names runtime outputs or other repos' files) | P2 |
| `anchors` | An in-page `#anchor` must match a GitHub heading slug or an HTML `id`/`name` | P1 |
| `license` | A license named in the README must match `LICENSE` or a manifest `license` field | P0 |
| `badges` | A CI/registry/coverage badge needs its backing workflow, manifest, or config | P1 |
| `markers` | A region marker must be paired, non-nested, non-duplicate, and a known region id | P0 |
| `links` (`--links`) | External URL reachability; a 4xx is P1, a timeout/5xx/429 is P2 | P1/P2 |
| `prose` (`--prose`) | Em dashes, stock AI words, marketing words, filler transitions, from `references/tells.md` | P2 |

Exit codes: `0` clean (or only non-strict findings), `1` a P0 finding (or a P1 with `--strict`),
`2` usage error or unreadable file. `--json` prints a structured report with no composite score.
`references/tells.md` and `check.py`'s prose lexicon must list the same entries — a test
enforces this — and every regex in `check.py` runs in linear time on hostile input
(`tests/test_check.py` pins a hostile-input time limit).

## CI template

`/readme-keeper:check --install-ci` copies `scripts/check.py` to
`.github/scripts/readme_check.py` and [`templates/readme-check.yml`](/plugins/readme-keeper/templates/readme-check.yml)
to `.github/workflows/readme-check.yml` in the **target** repo, as a diff the user approves. The
installed workflow runs offline (no `--links` by default) and needs no plugin installed — it is
a plain Python script invocation on pull requests.

## Fixture-based tests

Unlike plainspoken, readme-keeper's test suite exercises `check.py` as a real CLI program
against nine fixture repos under `tests/fixtures/` (Node/npm, Node/pnpm workspace, Go, Make,
Just, Python/poetry, Python/uv, Rust, and a Claude Code plugin shape) covering every supported
package manager and manifest shape. Fixture `README.md` files are themselves test input, so
they are the one folder exempt from the plugin's own "every folder has a README.md" rule
(`CLAUDE.md`'s Documentation section).

## Change navigation

- **When to consult this page:** changing a mode's routing rule, a `check.py` check or its
  severity, a type reference under `references/types/`, or the CI template.
- **Extension points:** add a new project-type reference under `references/types/<type>.md` and
  add its signal row to `SKILL.md`'s type table; add a new `check.py` check following the
  existing severity convention (P0 blocks CI, P1 is `--strict`-only, P2 is informational).
- **Invariants:** `check.py` stays a single stdlib file (the CI template copies it verbatim —
  never import another plugin file from it); `references/tells.md` and the lexicon in `check.py`
  must match; `update` never edits text outside marker pairs.
- **Focused tests:** `plugins/readme-keeper/tests/test_check.py` (checker against the fixture
  repos) and `test_evals.py` (eval-case schema). `evals/` is development-only, run manually per
  `evals/README.md`.
- **Minimal validation:** `cd plugins/readme-keeper && uv run --with pytest pytest -q`; style
  with `uvx ruff check . && uvx ruff format --check .`; `python3 -m doctest
  skills/readme-keeper/scripts/check.py` for the script's own doctests. The
  `readme-keeper-tests.yml` workflow (see
  [security automation](../../operations/security-automation.md#per-plugin-test-gates)) runs the
  pytest suite on any PR touching `plugins/readme-keeper/`.
- **Scope boundaries:** `check.py` never runs target-repo code; `--links` is its only network
  access and is opt-in. `evals/` never runs in CI.

## Related pages

- [Marketplace overview](../../marketplace/overview.md) — the manifest contract all three
  plugins share.
- [plainspoken overview](../plainspoken/overview.md) — the sibling plugin whose safeguards and
  prose-tell lexicon this plugin's `references/safeguards.md`/`tells.md` adapt.
- [Commit governance](../../governance/hooks-and-commits.md) — the folder-README and
  version-bump rules this plugin's commits follow, including the fixtures exemption.
