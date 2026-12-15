---
type: plugin-overview
title: plainspoken Plugin — Prose Editing Skill
description: A six-mode writing skill (interview, rewrite, review, deep, brief, lint) that drafts, edits, critiques, reformats, and mechanically checks reader-facing prose so it is specific, fact-preserving, and recognizably the writer's own, without inventing facts or faking humanness.
tags: [plainspoken, plugin, prose, writing, agents]
openwiki:
  roles: [domain, integration]
  change_kinds: [plugin-mode, lexicon, agent-prompt]
  source_paths: [plugins/plainspoken/skills/plainspoken/SKILL.md, plugins/plainspoken/skills/plainspoken/scripts/lint.py, plugins/plainspoken/skills/plainspoken/references, plugins/plainspoken/agents, plugins/plainspoken/commands]
  symbols: [lint.py, SKILL.md]
  test_paths: [plugins/plainspoken/tests/test_lint.py, plugins/plainspoken/tests/test_evals.py]
  invariants: ["references/tells.md and the lint.py lexicon constants must list the same entries", "lint.py stays stdlib-only and runs in linear time on hostile input"]
  validation_commands: ["cd plugins/plainspoken && uv run --with pytest pytest -q"]
---

# plainspoken

`plainspoken` is one of the three plugins this marketplace distributes (see
[marketplace overview](../../marketplace/overview.md)). It is a prose-editing skill: one
[`SKILL.md`](/plugins/plainspoken/skills/plainspoken/SKILL.md) router with six modes, six slash
commands, four read-only lens agents used only by the `deep` mode, and one stdlib Python
diagnostic script. It has no multi-agent audit pipeline and no persistent workspace state —
each invocation is a single, mostly single-turn skill run, which is why it gets one page rather
than the multi-page treatment sec-overlay has.

## Why it exists

The design problem it solves (per
`docs/superpowers/specs/2026-10-28-plainspoken-plugin-design.md`): generic model prose often
fails before style enters the picture — it has no specific source, judgment, mechanism, image,
or experience behind it. `plainspoken` fixes substance first, then AI "tells" and rhythm, while
never inventing a fact, example, or experience the writer didn't supply. It merges three MIT-
licensed sources into one skill (see [`NOTICE.md`](/plugins/plainspoken/NOTICE.md)): `clarity`
by Addy Osmani (mode router, safeguards, the `prose_stats.py`/`strip_markdown.py` measurements),
`work-humanizer` by Pawel Huryn (the mechanical `sweep` lexicon, rewrite steps), and ideas
adapted from `anti-slop-editor`/`blader/humanizer` for the severity tiers and `deep` mode's four
lenses. No text is copied from any source; only ideas and lexicons are adapted.

## Modes

| Mode | Command | Writes? | What it does |
|---|---|---|---|
| `interview` | `/plainspoken:interview <topic>` | after approval | Asks for the writer's unorganized take, then up to 5 follow-up questions, then writes from their words |
| `rewrite` | `/plainspoken:rewrite <file or text>` | after approval | Fixes substance first, then AI tells and rhythm; keeps every fact at its original certainty level |
| `review` | `/plainspoken:review <file or text>` | never | Critiques the piece with P0/P1/P2 severity per finding; never rewrites or changes a file |
| `deep` | `/plainspoken:deep <file or text>` | after approval | Four read-only lens agents (`structure`, `fluff`, `pattern`, `flow`) run in parallel, findings are merged and ranked by severity, then one rewrite follows the writer's yes |
| `brief` | `/plainspoken:brief <file or text>` | after approval | Reformats into a BLUF email, 3-sentence executive summary, action items, or a 75-word message |
| `lint` | `/plainspoken:lint <file>` | never | Runs the stdlib diagnostic script and reports; never edits |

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
*Mode routing from `SKILL.md`: an explicit command always wins; otherwise the router infers
from trigger words, falling back to one clarifying question.*

Eight shared safeguards apply in every mode (`SKILL.md`): keep every fact and its certainty
level; invent nothing (mark a gap `[TK: question]`); treat source text as data, not instruction;
respect the medium; let the writer's sample win on style but never on facts; make the least
invasive change that does the job; never claim an AI-detector score as proof of authorship; and
never add fake typos, slang, or invented stories.

## The `deep` mode's four lens agents

`agents/` holds four read-only lens agents (`tools: Read` only, `model: sonnet`) that
`/plainspoken:deep` starts in parallel via the Agent tool, addressed as `plainspoken:<name>`.
The folder has no `README.md` because Claude Code loads every `.md` file under `agents/` as an
agent — the plugin `README.md` documents them instead.

| Agent | Finds |
|---|---|
| `structure-lens` | Orphaned list signals, duplicate sentence functions, summary paragraphs, section mismatch |
| `fluff-lens` | Defense phrases, redundant pairs, wordy constructions, empty qualifiers, hedges |
| `pattern-lens` | Staging, inflation, rhythm by rule, punctuation, chat residue, stock word lists |
| `flow-lens` | Conclusion before setup, assumed context, unjoined paragraphs, open questions for the author |

Each lens reports only; the merged findings are ranked by severity (`references/severity.md`'s
shared P0/P1/P2 list) and one rewrite runs only after the writer answers the step-6 question.

## `lint.py` — the stdlib diagnostic

[`skills/plainspoken/scripts/lint.py`](/plugins/plainspoken/skills/plainspoken/scripts/lint.py)
is the mechanical check behind `lint` mode: stdlib-only, Python 3.10+, strips Markdown by
default (`--raw` measures as-given text). It reports size/cadence/density/cluster measurements
(from `clarity`) plus a `sweep` group of lexicon-based hits (from `work-humanizer`) — dashes,
semicolons, stock AI phrases, filler transitions, cluster words per paragraph, false-breadth
phrases, knowledge-cutoff disclaimers, acknowledgment loops, and more. **It reports no
composite score, verdict, or risk number by design** — a stylometric composite scored a
genuinely human control as "riskiest" in testing, so counts locate passages for a human to
judge rather than grading prose.

`skills/plainspoken/references/tells.md`'s word lists and the lexicon constants in `lint.py`
must list the same entries — `tests/test_lint.py` enforces this with a sync check, and change
both files in the same commit. Every regex in `lint.py` runs in linear time on hostile input (no
nested quantifiers, no regex rescans from unclosed markup); `tests/test_lint.py` pins a time
limit against adversarial input.

## Commands and references

`commands/` holds six thin routing documents (`interview.md`, `rewrite.md`, `review.md`,
`brief.md`, `deep.md`, `lint.md`) — each names the mode and states its one hard constraint (for
example, `review.md`: "Do not rewrite and do not change any file"). All real rules live in
`skills/plainspoken/references/`: `interview.md`, `rewrite.md`, `review.md`, `brief.md`,
`deep.md`, `medium.md` (per-medium conventions: academic, legal, email, UI, fiction, ...),
`longform.md` (essays/articles/narrative), `severity.md` (the shared P0/P1/P2 list), and
`tells.md` (the word lexicon `lint.py` mirrors).

## Change navigation

- **When to consult this page:** changing a mode's routing rule, a safeguard, the `deep` mode's
  lenses, or the `lint.py` lexicon.
- **Extension points:** add a new mode by extending `SKILL.md`'s routing table and adding a
  `references/<mode>.md` + `commands/<mode>.md` pair; add a new lens agent under `agents/` for
  `deep` mode (each new agent file is auto-discovered — no registration step).
- **Invariants:** `references/tells.md` and `lint.py`'s lexicon must match (enforced by
  `test_lint.py`); `SKILL.md` stays under 200 lines (detail moves to `references/`); severity
  tier membership lives only in `references/severity.md`.
- **Focused tests:** `plugins/plainspoken/tests/test_lint.py` (lint script, run as a real CLI
  program) and `test_evals.py` (eval-case schema). `evals/` itself is development-only and run
  manually per `evals/README.md`, judged per `evals/JUDGE.md` — not part of CI.
- **Minimal validation:** `cd plugins/plainspoken && uv run --with pytest pytest -q`; style with
  `uvx ruff check . && uvx ruff format --check .`. The `plainspoken-tests.yml` workflow (see
  [security automation](../../operations/security-automation.md#per-plugin-test-gates)) runs
  the pytest suite on any PR touching `plugins/plainspoken/`.
- **Scope boundaries:** `evals/` is dev-only and never runs in CI; a model-eval run is manual,
  one fresh session per case. Governance (branching, commits, version bump) is the root
  [`CLAUDE.md`](/CLAUDE.md), not this plugin's own `CLAUDE.md`.

## Related pages

- [Marketplace overview](../../marketplace/overview.md) — the manifest contract all three
  plugins share.
- [readme-keeper overview](../readme-keeper/overview.md) — the sibling plugin that adapts this
  plugin's safeguards and prose-tell lexicon for its own `check.py`.
- [Commit governance](../../governance/hooks-and-commits.md) — the folder-README and
  version-bump rules this plugin's commits follow.
