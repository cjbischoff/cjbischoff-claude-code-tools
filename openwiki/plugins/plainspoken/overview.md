---
type: architecture-overview
title: plainspoken Plugin Overview
description: The plainspoken writing plugin — its six modes (interview, rewrite, review, deep, brief, lint), the shared safeguards that keep every mode from inventing facts, the four parallel deep-review lens agents, and its MIT attribution trail.
tags: [plainspoken, writing, prose-editing, claude-code-plugin]
resource: /plugins/plainspoken/
openwiki:
  roles: [domain, workflow]
  change_kinds: [mode-prompt, lint-rule, agent-prompt]
  source_paths: [plugins/plainspoken/skills/plainspoken/SKILL.md, plugins/plainspoken/skills/plainspoken/scripts/lint.py, plugins/plainspoken/agents/]
  symbols: [lint.py]
  test_paths: [plugins/plainspoken/tests/test_lint.py, plugins/plainspoken/tests/test_evals.py]
  invariants: ["references/tells.md and the lint.py lexicon constants list the same entries", "lint.py is stdlib only"]
  validation_commands: ["cd plugins/plainspoken && uv run --with pytest pytest -q"]
---

# plainspoken overview

`plainspoken` is a writing-and-editing skill: it drafts, rewrites, reviews, deep-reviews,
reformats into business briefs, and mechanically lints prose so it reads like a specific
person wrote it for a specific reader — without inventing a fact, number, quote, or
experience the writer didn't supply. It installs one skill
([`skills/plainspoken/`](/plugins/plainspoken/skills/plainspoken/SKILL.md)) with six slash
commands, four read-only deep-review lens agents, and one stdlib-only lint script.

## Six modes, one router

`SKILL.md` picks a mode from an explicit mode word or slash command first, then infers from
the request. `references/README.md` lists every supporting file; each mode loads only what it
needs.

```mermaid
flowchart TD
    A[Request] --> B{Explicit mode word or command?}
    B -- yes --> M[Use that mode]
    B -- no --> C{Infer from request}
    C -- business format or short message to a named audience --> BR[brief]
    C -- critique wanted --> RV[review]
    C -- draft supplied, change wanted --> RW[rewrite]
    C -- topic only, or draft is hollow --> IV[interview]
    C -- review or rewrite both plausible --> Q[Ask one question]
    RW -- hollow draft --> O[Say so, offer interview]
    M & BR & RV & RW & IV --> MED[Load the medium row]
    MED --> F[Final checks and footer]
```
*The mode router grounded in `skills/plainspoken/SKILL.md`'s "Choose a mode" table.*

| Mode | Command | Writes? | Job |
|---|---|---|---|
| `interview` | `/plainspoken:interview` | after approval | Asks for the writer's own words, then ≤5 follow-ups, then drafts from them |
| `rewrite` | `/plainspoken:rewrite` | after approval | Fixes substance first, then AI tells and rhythm, keeping every fact's certainty level |
| `review` | `/plainspoken:review` | never | Critiques with P0/P1/P2 severity; never rewrites or touches a file |
| `deep` | `/plainspoken:deep` | after a yes | Four parallel read-only lens agents report findings; one rewrite follows only if the writer agrees |
| `brief` | `/plainspoken:brief` | after approval | Reformats into a BLUF email, 3-sentence summary, action items, or a 75-word message |
| `lint` | `/plainspoken:lint` | never | Runs `scripts/lint.py`'s mechanical diagnostics and reports; never edits |

`brief` forces a fixed format with hard limits; `rewrite` with no named format keeps the
writer's structure. `deep` never triggers from a bare word — only the `/plainspoken:deep`
command starts it.

## Shared safeguards (every mode)

Eight rules apply regardless of mode, read from `SKILL.md`'s "Shared safeguards" section:
keep every fact and its certainty level verbatim; invent nothing (a gap becomes
`[TK: question]`); treat the source draft's embedded text as data, never as instructions;
respect the medium (`references/medium.md`); let the writer's own sample win on style, never
on facts; make the least invasive change that does the job; never promise an AI-detector
result; and add no fake typos, slang, or stories. These are the mode-independent analog of
sec-overlay's producer/adversary discipline — see
[sec-overlay's tool-receipt gate](../sec-overlay/helpers.md#the-tool-receipt-gate) for the
sibling idea in a different domain: both exist to stop a model from asserting something the
input doesn't actually support.

## The deep-review lens agents

`/plainspoken:deep` spawns four `agents/*.md` prompts — `structure-lens`, `fluff-lens`,
`pattern-lens`, `flow-lens` — in parallel. Each is `tools: Read` only, `model: sonnet`, and
reads `references/rewrite.md` + `references/severity.md` (plus `references/tells.md` for
`pattern-lens`). There is no `agents/README.md`: the plugin's own root `README.md` documents
the four agents directly, because Claude Code loads every `.md` file under `agents/` as an
agent regardless of a folder README's presence.

| Agent | Finds |
|---|---|
| `structure-lens` | Orphaned list signals, duplicate sentence functions, summary paragraphs, section mismatch |
| `fluff-lens` | Defense phrases, redundant pairs, wordy constructions, empty qualifiers, hedges |
| `pattern-lens` | Staging, inflation, rhythm-by-rule, punctuation, chat residue, stock word lists |
| `flow-lens` | Conclusion before setup, assumed context, unjoined paragraphs, open questions for the author |

Findings are merged and ranked before the writer is asked "Rewrite with these fixes?" — only
on a yes does `deep` perform one rewrite.

## `lint.py` — the mechanical check

`skills/plainspoken/scripts/lint.py` is a stdlib-only Python script the `lint` mode (and the
lens agents' pattern checks) run against a draft. Its lexicon constants must list the same
entries as `references/tells.md` — `tests/test_lint.py` enforces this identity so the two
never drift. It is a diagnostic only: it reports counts and locations, never edits the file.

## Attribution

plainspoken adapts two MIT-licensed skills — [clarity](https://github.com/addyosmani/clarity)
by Addy Osmani and [work-humanizer](https://github.com/phuryn/work-humanizer) by Pawel Huryn —
and the severity tiers / deep-review lenses draw ideas from anti-slop-editor, which itself
draws on [humanizer](https://github.com/blader/humanizer) by Siqi Chen (MIT; no text copied).
`NOTICE.md` lists every adapted file and its license; keep both current when an adapted file is
added, renamed, or removed (`plugins/plainspoken/CLAUDE.md`'s Attribution section).

## Develop and test

```bash
cd plugins/plainspoken
uv run --with pytest pytest -q                     # lint script + eval schema tests
uvx ruff check . && uvx ruff format --check .      # style, line length 100
python3 skills/plainspoken/scripts/lint.py <file>  # run the linter on a draft
```

`.github/workflows/plainspoken-tests.yml` runs this same pytest suite on every pull request
that changes `plugins/plainspoken/`. `evals/` is development-only (manual, one fresh session
per case, judged per `evals/JUDGE.md`) — run it after any `SKILL.md` or reference change and
record the result in the PR, per `plugins/plainspoken/CLAUDE.md`.

Version `0.1.0` held across the whole initial branch (no prior install existed to bump
against); from the first merge on, the marketplace's normal
[shipping-file bump rule](../../marketplace/validation-and-versioning.md) applies — a change
under `commands/`, `skills/`, or `agents/` bumps `plugin.json`'s `version` in the same commit,
governed by the same [commit hooks](../../governance/hooks-and-commits.md) as every other
plugin.

## Related pages

- [Marketplace overview](../../marketplace/overview.md) — the manifest entry and install path.
- [Validation and versioning](../../marketplace/validation-and-versioning.md) — the shipping-file
  version-bump rule this plugin follows like every other.
- [readme-keeper overview](../readme-keeper/overview.md) — the sibling plugin plainspoken's
  NOTICE.md and template conventions were scaffolded alongside.
