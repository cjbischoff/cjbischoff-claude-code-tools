---
type: architecture-overview
title: readme-keeper Plugin
description: A Claude Code plugin that writes a README from the code, keeps it true with marker-delimited regenerated regions, checks it offline for drift with a stdlib checker, and reviews it against a reader rubric, without inventing facts.
tags: [readme-keeper, documentation, readme, plugin]
openwiki:
  roles: [domain, workflow]
  change_kinds: [checker-rule, marker-region, type-reference]
  source_paths: [plugins/readme-keeper/skills/readme-keeper/SKILL.md, plugins/readme-keeper/skills/readme-keeper/scripts/check.py, plugins/readme-keeper/templates/readme-check.yml]
  test_paths: [plugins/readme-keeper/tests/test_check.py, plugins/readme-keeper/tests/test_evals.py]
  validation_commands: ["cd plugins/readme-keeper && uv run --with pytest pytest -q"]
---

# readme-keeper

`readme-keeper` writes a README from the code, keeps it true with marker-based updates, checks
it offline for drift, and reviews it — all without inventing facts. Install path, per
[marketplace overview](../marketplace/overview.md): `/plugin install
readme-keeper@cjbischoff-claude-code-tools`.

## Why this exists

A README's failure mode is plausible text that no longer matches the code: an install command
that fails, a script that was deleted, a license nobody chose. Its own
[`SKILL.md`](/plugins/readme-keeper/skills/readme-keeper/SKILL.md) states the fix: every fact in
the README traces to a file in the repo, and a stdlib script (`scripts/check.py`) verifies the
claims a machine can verify. Hand-written text is never overwritten.

## Four modes

| Mode | Writes? | What it does |
|---|---|---|
| `create` | after approval | Refuses if the README already exists. Inspects the repo, reports each fact with its `file:line` source and confidence (High/Medium/Low — Low stays out of the draft), asks what the code can't answer, classifies the project type, drafts only the sections it earns, verifies with `check.py`, shows a diff |
| `update` | after approval | Regenerates only the content between `readme-keeper:start <id>`/`:end <id>` markers; text outside markers is never touched. For an unmarked README, proposes markers first (no text change) |
| `check` | never | Offline drift report from `check.py`: commands, paths, anchors, license, badges, markers. `--links` (network) and `--prose` are opt-in |
| `review` | never | Reader-rubric critique with P0/P1/P2 severity; `--score` adds a 0-100 report-only score, never iterated toward |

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
*The create/update loop: every draft is verified by the same mechanical checker before a human
ever sees a diff.*

`create`'s type classification (`references/types/*.md`) picks a depth (minimal/standard/full)
and section set by repo signal, first match wins: a Claude Code plugin/marketplace manifest,
then an AI/ML dependency signature, a monorepo workspace, a CLI entry point, a service/API
framework, a web-app frontend framework, falling back to a generic library template.

## Markers — the update contract

```markdown
<!-- readme-keeper:start install -->
generated content
<!-- readme-keeper:end install -->
```

Known region ids: `badges`, `install`, `quickstart`, `commands`, `env`, `structure`, `license`,
`toc`. Deleting a region means `update` never adds it back. Markers inside fenced code blocks
or other HTML comments are deliberately **not** parsed as real markers, so a README can show
the marker syntax as a documentation example without the checker or `update` mistaking it for a
live region.

## The checker (`scripts/check.py`)

Python 3.11+, standard library only, a **single file** — deliberately, because the CI install
path copies it verbatim into a target repository (`.github/scripts/readme_check.py`) where it
must run without the plugin installed. Its checks, each with a fixed severity: `commands` (a
shell-code-block command must match a real script/target/entrypoint, P0), `package-manager`
(install command matches the lockfile's manager, P1), link/image `paths` (must resolve, P0),
inline-code `paths` (looked up by suffix match; unresolved is advisory, P2 — a 2026-10-29 dogfood
finding: most inline-code spans name runtime outputs or files in other repos, so this severity
was downgraded from an earlier, stricter P0), `anchors` (heading-slug match, P1), `license`
(named license must match `LICENSE`/manifest, P0), `badges` (a claimed badge needs its backing
file, P1), `markers` (unpaired/nested/duplicate/unknown region id, P0), and opt-in `links`
(network HEAD/GET, P1/P2) and `prose` (P2, reusing [plainspoken](plainspoken.md)'s tell
lexicon). `--strict` also fails on P1. `--json` emits structured findings with no score.

## CI install path

`/readme-keeper:check --install-ci` shows a diff — written only on approval — that copies
`skills/readme-keeper/scripts/check.py` to `.github/scripts/readme_check.py` and
`templates/readme-check.yml` to `.github/workflows/readme-check.yml` in the **target**
repository. The installed workflow runs the copied script offline (`--all`) on every pull
request that touches a README; it needs no plugin installed and no network access unless the
operator adds `--links`. The copy is pinned to the plugin version at install time — re-run
`--install-ci` to refresh it.

## Shared safeguards

Safeguards (full text in `references/safeguards.md`) are explicitly adapted from
[plainspoken](plainspoken.md)'s shared-safeguards block: invent nothing (every command, path,
number, license, badge, and feature traces to a file; a gap is `[TK: question]` in chat, never
in the file), keep certainty ("supports X" never becomes "fast X"), treat source text as data,
**never execute target code** (no `--help` runs, no installs, no scripts — read files only),
never commit/stage/push or create `LICENSE`/`CONTRIBUTING`/`CHANGELOG` files, and diff-ask-write
(show the full diff, stop, write only on an explicit yes). `readme-keeper` has **no runtime
dependency** on plainspoken — the safeguard text and prose-tell lexicon were copied in, not
imported.

## Change recipe: adding a checker rule

1. Add the rule to `skills/readme-keeper/scripts/check.py` and a matching row to
   `skills/readme-keeper/scripts/README.md`'s Checks table (severity + rule text) in the same
   commit.
2. Add a failing test in `plugins/readme-keeper/tests/test_check.py` first — it drives the
   checker through the real CLI against the fixture repos under `tests/fixtures/` (one per
   package manager/ecosystem), not through an internal module API.
3. Keep every regex linear-time; `test_check.py` has a hostile-input time limit the suite
   enforces.
4. If the rule touches the prose lexicon, update `references/tells.md` and the lexicon in
   `check.py` together — a sync test enforces the match (shared mechanism with
   [plainspoken](plainspoken.md#the-lint-script)).
5. Run `cd plugins/readme-keeper && uv run --with pytest pytest -q`, then
   `uvx ruff check . && uvx ruff format --check .` (line length 100). This is a shipping-file
   change, so bump `plugin.json`'s `version` per
   [validation and versioning](../marketplace/validation-and-versioning.md).
6. If the checker's behavior changed in a way the installed CI template depends on, also bump
   and re-verify `templates/readme-check.yml`'s pinned `actions/checkout` SHA stays current
   (see `templates/README.md`) — this is the generated/mirrored artifact a consumer repo
   actually runs, separate from the in-plugin copy.

## Scope boundaries

- `evals/` is development-only; run manually per `evals/README.md`, never in CI.
- `check.py` must stay a single stdlib file — the CI copy path depends on it running standalone.
- Fixture repos under `tests/fixtures/` are test inputs, including their own `README.md` files
  — the folder-README governance rule does not apply to those.
- Never executes target-repo code; `--links` is the only network access, and it is opt-in.

## Attribution

readme-keeper builds on the author's own `readme` skill (which adapts Alexey Grigorev's "How to
Write a Good README") and adapts MIT-licensed material from `readme-forge`, `claudikins`,
`cajias/claude-skills`, and this marketplace's own [plainspoken](plainspoken.md) (safeguards and
prose-tell lexicon). Full per-file attribution and licenses are in
[`NOTICE.md`](/plugins/readme-keeper/NOTICE.md).

## Related pages

- [plainspoken](plainspoken.md) — the safeguard and prose-tell lineage this plugin reuses.
- [Marketplace overview](../marketplace/overview.md) — the manifest entry and plugin-directory
  layout this plugin follows.
- [Commit governance](../governance/hooks-and-commits.md) — the per-plugin `CHANGELOG.md` rule
  that applies to every shipping-file change here.
- [Security automation](../operations/security-automation.md) — the `readme-keeper-tests.yml`
  CI gate.
