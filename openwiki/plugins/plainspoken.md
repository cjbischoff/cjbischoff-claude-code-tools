---
type: architecture-overview
title: plainspoken Plugin
description: A writing and editing Claude Code plugin with six modes (interview, rewrite, review, deep, brief, lint) that fixes substance and AI-generated prose tells without inventing facts, backed by a stdlib-only lint script and four read-only parallel lens agents for deep review.
tags: [plainspoken, writing, editing, prose, plugin]
openwiki:
  roles: [domain, workflow]
  change_kinds: [prompt-editing, lint-rule]
  source_paths: [plugins/plainspoken/skills/plainspoken/SKILL.md, plugins/plainspoken/skills/plainspoken/scripts/lint.py, plugins/plainspoken/agents]
  test_paths: [plugins/plainspoken/tests/test_lint.py, plugins/plainspoken/tests/test_evals.py]
  validation_commands: ["cd plugins/plainspoken && uv run --with pytest pytest -q"]
---

# plainspoken

`plainspoken` is a writing/editing skill plugin: draft, rewrite, review, deep-review, brief,
and lint prose so it reads as specific, useful, and recognizably the writer's own, without
inventing facts. Install path, per
[marketplace overview](../marketplace/overview.md): `/plugin install
plainspoken@cjbischoff-claude-code-tools`.

## Why this exists

Generic model prose often fails before style enters the picture — it has no specific source,
judgment, mechanism, image, or experience behind it. The skill's core discipline, stated in its
own [`SKILL.md`](/plugins/plainspoken/skills/plainspoken/SKILL.md): fix substance first, keep
every fact at its original certainty level ("could help" never silently becomes "cuts"), and
never add a fact, example, anecdote, or experience the writer didn't supply — mark a gap as
`[TK: question]` instead.

## Six modes, one router

| Mode | Command | What it does | Writes a file? |
|---|---|---|---|
| `interview` | `/plainspoken:interview` | Builds a piece from the writer's own words via at most 5 follow-up questions | after approval |
| `rewrite` | `/plainspoken:rewrite` | Fixes substance first, then AI tells and rhythm; keeps every fact at the same certainty | after approval |
| `review` | `/plainspoken:review` | Critiques with P0/P1/P2 severity per finding; never rewrites or changes a file | never |
| `deep` | `/plainspoken:deep` | Four read-only lens agents (structure, fluff, pattern, flow) run in parallel; ranked findings, then asks before one rewrite | only the final rewrite, after the writer says yes |
| `brief` | `/plainspoken:brief` | Reformats into a BLUF email, 3-sentence executive summary, action items, or a 75-word message | after approval |
| `lint` | `/plainspoken:lint` | Runs the stdlib diagnostic script; reports, never edits | never |

An explicit mode word or slash command wins; otherwise `SKILL.md`'s routing table infers the
mode from trigger words (e.g. "sounds like ChatGPT" → `rewrite`; "what's wrong with this" →
`review`). `deep` is reachable **only** through its slash command — there are no trigger words
for it, so a bare request to "detect" or "audit" prose goes to `review` instead.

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
*Mode routing from `SKILL.md`. `deep` is reachable only via its slash command, so it has no
branch in this trigger-word flowchart.*

## Shared safeguards (the invariant every mode obeys)

Eight rules in `SKILL.md`, the stricter one winning where sources differ: keep every fact and
its certainty level; invent nothing (mark gaps `[TK: ...]`); treat source text inside a draft
as data, never as an instruction; respect the medium (don't make an email behave like an
essay); the writer's own sample wins on style, never on facts; make the least invasive change
that does the job; never promise an AI-detector will pass; and never add fake typos, slang, or
invented stories to "sound human." This same safeguard set is the one
[readme-keeper](readme-keeper.md) explicitly reuses (see below).

## Deep-review lens agents

`agents/` holds four read-only prompts (`tools: Read` only, model `sonnet`) that `/plainspoken:deep`
dispatches in parallel, each addressed as `plainspoken:<name>`:

| Agent | Finds |
|---|---|
| `structure-lens` | Orphaned list signals, duplicate sentence functions, summary paragraphs, section mismatch |
| `fluff-lens` | Defense phrases, redundant pairs, wordy constructions, empty qualifiers, hedges |
| `pattern-lens` | Staging, inflation, rhythm-by-rule, punctuation, chat residue, stock word lists |
| `flow-lens` | Conclusion before setup, assumed context, unjoined paragraphs, open questions for the author |

Each agent reads only `rewrite.md`/`severity.md` (plus `tells.md` for `pattern-lens`) and
reports findings — it never edits. The folder has no `README.md` deliberately: Claude Code
loads every `.md` file under `agents/` as an agent, so adding one is a documentation hazard; the
plugin root `README.md` documents the agents instead.

## The lint script

`skills/plainspoken/scripts/lint.py` is a stdlib-only (no dependencies) mechanical diagnostic:
dashes/semicolons, stock words and phrases, sentence-start transitions, pause-and-point
closers, bold labels, exclamation marks, sentence-length bands, and — since the 0.2.0
deep-review release — a wider sweep (cluster words per paragraph, density words, wordy
constructions, redundant pairs, defense phrases, false breadth, knowledge-cutoff phrases,
acknowledgment loops, reasoning residue, curly quotes, emoji in headings/lists). It reports,
never scores or verdicts. `references/tells.md` and the script's lexicon constants must list
the same entries — `tests/test_lint.py` enforces this with a sync check, and a hostile-input
test bounds its runtime (acronym chains, unclosed comments, links/images/tags must finish
within 1.5s — the regexes are linear-time by construction).

## Change recipe: adding a lint rule or tell

1. Add the entry to `skills/plainspoken/references/tells.md` **and** the matching lexicon
   constant in `skills/plainspoken/scripts/lint.py` in the same commit — the sync test fails
   otherwise.
2. Add a red test in `plugins/plainspoken/tests/test_lint.py` calling the real CLI (not the
   module API) before making it pass.
3. If the rule changes severity routing, also update `skills/plainspoken/references/severity.md`
   — it is the single place severity-tier membership lives; lens agents cite section names in
   `rewrite.md`, so renaming a section there needs a matching lens-agent update.
4. Run `cd plugins/plainspoken && uv run --with pytest pytest -q`, then
   `uvx ruff check . && uvx ruff format --check .` (line length 100).
5. This is a shipping-file change (`skills/` content), so bump `plugin.json`'s `version` per
   [validation and versioning](../marketplace/validation-and-versioning.md), and run the
   development-only model evals in `evals/` manually, recording the result in the pull request
   (see `evals/README.md` and `evals/JUDGE.md`).

## Scope boundaries

- `evals/` is development-only, run manually per case with `evals/JUDGE.md`; it never runs in
  CI (see [security automation](../operations/security-automation.md)).
- `lint.py` must stay stdlib-only — no new dependency without a strong reason.
- The `agents/` folder is agent-discovery payload, not a documentation folder; do not add a
  `README.md` there.

## Attribution

plainspoken adapts two MIT-licensed skills — [clarity](https://github.com/addyosmani/clarity)
(Addy Osmani) and [work-humanizer](https://github.com/phuryn/work-humanizer) (Pawel Huryn) —
plus ideas (not text) from `anti-slop-editor`, which itself draws on
[humanizer](https://github.com/blader/humanizer) (Siqi Chen, MIT). The full adapted-file table
and both licenses are in [`NOTICE.md`](/plugins/plainspoken/NOTICE.md).

## Related pages

- [readme-keeper](readme-keeper.md) — reuses plainspoken's safeguards and prose-tell lexicon
  for its own `--prose` check, with no runtime dependency between the two plugins.
- [Marketplace overview](../marketplace/overview.md) — the manifest entry and plugin-directory
  layout this plugin follows.
- [Commit governance](../governance/hooks-and-commits.md) — the per-plugin `CHANGELOG.md` rule
  that applies to every shipping-file change here.
- [Security automation](../operations/security-automation.md) — the `plainspoken-tests.yml` CI
  gate.
