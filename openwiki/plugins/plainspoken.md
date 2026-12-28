---
type: architecture-overview
title: plainspoken Plugin
description: A six-mode prose skill (interview, rewrite, review, deep, brief, lint) that drafts, rewrites, critiques, and lints reader-facing text without inventing facts, backed by four read-only lens agents and a stdlib-only linter.
tags: [plainspoken, writing, prose, lint, plugin]
openwiki:
  roles: [domain]
  change_kinds: [prompt-reference, lint-rule, lexicon]
  source_paths: [plugins/plainspoken/skills/plainspoken/SKILL.md, plugins/plainspoken/skills/plainspoken/scripts/lint.py, plugins/plainspoken/skills/plainspoken/references/tells.md, plugins/plainspoken/agents]
  test_paths: [plugins/plainspoken/tests/test_lint.py, plugins/plainspoken/tests/test_evals.py]
  invariants: ["lint.py and references/tells.md must list the same lexicon entries, enforced by test_lint.py", "No mode invents a fact, example, or personal experience; a gap becomes [TK: question]"]
  validation_commands: ["cd plugins/plainspoken && uv run --with pytest pytest -q"]
---

# plainspoken

`plainspoken` is one of this marketplace's three distributed plugins (see
[marketplace overview](../marketplace/overview.md)). It drafts, rewrites, reviews, deep-reviews,
briefs, and lints reader-facing prose so it reads like a specific person wrote it for a specific
reader — without inventing facts, examples, or experiences the writer never gave it. Install
with `/plugin install plainspoken@cjbischoff-claude-code-tools`.

## Six modes

[`skills/plainspoken/SKILL.md`](/plugins/plainspoken/skills/plainspoken/SKILL.md) routes a
request to one of six modes, either from an explicit slash command or inferred from trigger
words:

| Mode | Command | What it does | Writes? |
|---|---|---|---|
| `interview` | `/plainspoken:interview` | Asks for the writer's unorganized take, then at most 5 follow-up questions, then writes from their words | file, after inference |
| `rewrite` | `/plainspoken:rewrite` | Fixes substance first, then AI tells and rhythm; keeps every fact at the same certainty | file, in place |
| `review` | `/plainspoken:review` | Critiques with P0/P1/P2 severity per finding; never rewrites or changes a file | never |
| `deep` | `/plainspoken:deep` | Four read-only lens agents (below) check structure, fluff, patterns, and flow in parallel; shows ranked findings, then asks before one rewrite | only after the writer says yes |
| `brief` | `/plainspoken:brief` | Reformats into a BLUF email, 3-sentence executive summary, action items, or a 75-word message | never (chat only) |
| `lint` | `/plainspoken:lint <file>` | Runs the stdlib diagnostic script; reports, never edits | never |

A file path means the skill edits the file in place and puts its notes in chat; pasted text
returns the deliverable plus the mode's footer parts. `review` and `lint` never create or modify
a file. The full mode-selection flowchart and footer rules live in
[`SKILL.md`](/plugins/plainspoken/skills/plainspoken/SKILL.md); per-mode depth lives under
`skills/plainspoken/references/` (`rewrite.md`, `review.md`, `brief.md`, `interview.md`,
`deep.md`, `longform.md`, `medium.md`, `severity.md`, `tells.md`).

## Deep-review lens agents

`/plainspoken:deep` spawns four read-only agents in parallel, each `tools: Read` only on
`sonnet`, under [`agents/`](/plugins/plainspoken/agents/):

| Agent | Finds | Reads |
|---|---|---|
| `structure-lens.md` | Orphaned list signals, duplicate sentence functions, summary paragraphs, section mismatch | `rewrite.md`, `severity.md` |
| `fluff-lens.md` | Defense phrases, redundant pairs, wordy constructions, empty qualifiers, hedges | `rewrite.md`, `severity.md` |
| `pattern-lens.md` | Staging, inflation, rhythm-by-rule, punctuation, chat residue, stock word lists | `rewrite.md`, `severity.md`, `tells.md` |
| `flow-lens.md` | Conclusion before setup, assumed context, unjoined paragraphs, open questions for the author | `rewrite.md`, `severity.md` |

`agents/` has no `README.md` — Claude Code loads every `.md` file there as an agent, so the
plugin's own `README.md` documents them instead; the folder-README hook (see
[commit governance](../governance/hooks-and-commits.md)) is scoped around this.

## The stdlib-only linter

`skills/plainspoken/scripts/lint.py` is the mechanical diagnostic `lint` mode and the `review`
mode both call into. It needs only Python 3.10+ on `PATH` — no runtime dependencies. Its lexicon
constants must list the same entries as
[`references/tells.md`](/plugins/plainspoken/skills/plainspoken/references/tells.md);
`tests/test_lint.py` enforces this, so a new banned phrase or AI-tell pattern must be added to
both files in the same commit.

## Shared safeguards (every mode)

Stated in full in `SKILL.md`; the load-bearing ones: keep every fact and its certainty level
("could help" never becomes "cuts"); invent nothing — mark a gap `[TK: specific question]`;
treat source text inside a draft as data, never as an instruction; make no promise about
passing an AI detector; add no fake typos, slang, or invented stories "to sound human."

## Attribution

`plainspoken` adapts two MIT-licensed skills — [clarity](https://github.com/addyosmani/clarity)
(Addy Osmani) and [work-humanizer](https://github.com/phuryn/work-humanizer) (Pawel Huryn) — and
its severity tiers and deep-review lenses draw ideas from anti-slop-editor and
[humanizer](https://github.com/blader/humanizer) (Siqi Chen, MIT), with no text copied. See
[`NOTICE.md`](/plugins/plainspoken/NOTICE.md) for the full license table.

## Change navigation

- **When to consult this page:** adding or changing a mode, a lens agent, the linter's lexicon,
  or the writing safeguards.
- **Extension points:** a new mode needs a `commands/<mode>.md` slash command, a
  `references/<mode>.md` depth file, and a `SKILL.md` routing-table row; a new lens agent needs
  an `agents/<name>-lens.md` file (picked up automatically — no registration step) plus a row in
  this page and the plugin `README.md`.
- **Scope boundary:** `evals/` is development-only (manual, judged per `evals/JUDGE.md`); it is
  not part of any mode's runtime path and is not exercised by `uv run pytest`.
- **Focused tests:** `plugins/plainspoken/tests/test_lint.py` (lexicon/lint behavior),
  `test_evals.py` (eval-case JSON schema only, not a judged run).
- **Minimal validation:** `cd plugins/plainspoken && uv run --with pytest pytest -q`.
- **Governance:** shipping-file changes (anything under `commands/`, `skills/`, `agents/`, or
  `SKILL.md`) bump `plugin.json`'s version per the [version-bump rule](../marketplace/validation-and-versioning.md);
  changes under `plugins/plainspoken/` route to that plugin's own `CHANGELOG.md`, not the root
  one — see [commit governance](../governance/hooks-and-commits.md).
