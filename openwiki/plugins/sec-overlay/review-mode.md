---
type: architecture-overview
title: sec-overlay Diff-Scoped Review Mode
description: The sec_overlay.cli review track, a lighter, diff-scoped alternative to the full audit pipeline used for pull-request review — prepare, dispatch, consume, the retract-only reflection pass, sessions, the PR poster, and the position/profile gates.
tags: [sec-overlay, review-mode, pr-review, diff-scoped, reflection]
openwiki:
  roles: [workflow, integration]
  change_kinds: [review-pipeline, gate]
  source_paths: [plugins/sec-overlay/skills/sec-overlay/SKILL.md, plugins/sec-overlay/skills/sec-overlay/helpers/sec_overlay/cli.py, plugins/sec-overlay/skills/sec-overlay/helpers/sec_overlay/review_agent.py, plugins/sec-overlay/skills/sec-overlay/helpers/sec_overlay/reflection.py, plugins/sec-overlay/skills/sec-overlay/helpers/sec_overlay/review_findings.py, plugins/sec-overlay/skills/sec-overlay/agents/review-file.md, plugins/sec-overlay/skills/sec-overlay/agents/review-plan.md, plugins/sec-overlay/skills/sec-overlay/agents/review-filter.md]
  test_paths: [plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_review_agent.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_review_live.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_reflection.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_review_profiles.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_sessions.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_pr_poster.py]
  invariants: ["judge/validate-style field races are avoided by dispatching one agent, persisting its return, then dispatching the next", "review-filter can only retract a finding, never add/rank/rewrite one", "PROTECTED_SUBJECT_CLASSES is a hardcoded veto no reflection verdict can override", "a file with no recorded agent return or verdict fails open (zero findings, listed in a skip ledger) rather than aborting the pass", "resuming a review with a different --model string is rejected (exit 2), never silently mixed"]
  validation_commands: ["uv run pytest tests/test_review_agent.py tests/test_reflection.py tests/test_review_profiles.py -q"]
---

# Diff-scoped review mode

The full [audit pipeline](pipeline.md) answers "what's wrong with this codebase". Review mode
answers a narrower question fast: "what's wrong with *this diff*" — the track behind a
pull-request-review workflow. It is driven by `sec_overlay.cli review`, not the 28-phase
`PHASE_TABLE`, and runs one lightweight `review-file` agent per changed file instead of the full
investigate/critic/judge/validate ladder.

## Why a separate track

The full pipeline's cost (recon, architecture, threat-model, the investigate gate ladder, three
rounds of adversarial validation) is justified for a point-in-time deep audit but far too much
for "review the 6 files this PR touched." Review mode reuses the same safety primitives — the
[tool-receipt gate](helpers.md#the-tool-receipt-gate), the trust envelope, the disk-is-truth
agent-return convention — but drops the phase-adversary and FP-ladder machinery in favor of one
producer agent per file plus a single retract-only fact-check pass.

## Prepare → dispatch → consume

Review mode has no phase driver; it is a loop the main agent runs directly, over one
`review-file` subagent per reviewable file:

```mermaid
flowchart TD
    P["1 prepare<br/>cli review --prepare"] --> PL["review_plan.json +<br/>one review-file prompt per file"]
    PL --> D["2 dispatch<br/>review-file subagent per file (sonnet)"]
    D --> REC1["record_agent_return per file"]
    REC1 --> PR["3 prepare-reflection<br/>cli review --prepare-reflection"]
    PR --> RL["reflection_plan.json +<br/>one review-filter prompt per kept-finding file"]
    RL --> DR["4 dispatch reflection<br/>review-filter subagent per file (sonnet)"]
    DR --> REC2["record_agent_return per file"]
    REC2 --> C["5 consume<br/>cli review (no flag)"]
    C --> GATE["position gate -> apply_profile -> reflection filter -> receipt gate"]
    GATE --> OUT["report.md + review_ledger.json"]
```
*Five steps, two agent-dispatch rounds; every step after the first reads prior results back from
disk rather than trusting a subagent's chat summary. Grounded in `SKILL.md`'s "Review mode
(diff-scoped)" section.*

1. **Prepare** — `uv run python -m sec_overlay.cli review --base <ref> --prepare` writes
   `runs/review_plan.json` (one entry per reviewable file: path, resolved rule text, diff, other
   changed files) and renders one prompt per entry from `agents/review-file.md` under
   `runs/review_prompts/<slug>.md`. A unit whose diff spans at least `PLAN_LINE_THRESHOLD` (100)
   lines first gets an advisory `agents/review-plan.md` pass (`sec_overlay.review_agent.plan_guidance_from_return`);
   its severity-ordered plan is injected into `review-file.md`'s `{{PLAN_GUIDANCE}}` as hints
   only — never a finding, never a mechanical receipt. Invalid guidance JSON fails open: the
   review prompt renders without it, and `runs/plan_skips.json` records the skip.
2. **Dispatch** — spawn a `review-file` subagent (sonnet) per entry in a fresh context, then
   persist its final return with `workspace.record_agent_return(ws, <label>, <text>)` — never
   depend on the subagent's chat summary propagating. Dispatch in waves of three to four,
   matching the audit pipeline's fan-out rule, never exceeding `--concurrency` (default 8,
   ceiling 128) live subagents — the Python core validates and records this bound but never
   dispatches an agent itself, so the dispatching agent is the enforcement point.
3. **Prepare reflection** — `cli review --base <ref> [--profile general] --prepare-reflection`
   reads the recorded review returns, runs the position gate and `apply_profile`, and for each
   file with kept findings renders a `review-filter` prompt under `runs/reflection_prompts/`,
   listed in `runs/reflection_plan.json`. No verdict is applied yet.
4. **Dispatch reflection** — spawn a `review-filter` subagent per plan entry, persist its return
   as `{"base": <sha>, "head": <sha>, "verdict": {...}}` — the base/head envelope rejects a
   verdict captured for a different diff pair.
5. **Consume** — `cli review --base <ref> [--profile general] [--model <id>]` reads both the
   review returns and the reflection verdicts back from disk and runs the full gate chain:
   **position gate** → `apply_profile` → **reflection filter** (`apply_verdict`) → the
   **receipt gate**. A file with no recorded verdict fails open as a `ReflectionSkip`, keeping
   its findings rather than silently dropping them. Pass the identical `--model` string used in
   steps 1-4; a resumed consume with a different model is rejected (exit 2) rather than silently
   mixing findings from two models on one manifest.

The skill never parses a subagent's return itself and never decides what a finding is —
`sec_overlay.review_agent.parse_review_response` is the sole parser. Every `review-file` finding
carries `REVIEW_AGENT_CLAIM` (`llm-claimed:review-agent`) as evidence and `FindingStatus.RAW`,
both fixed in code, never trusted from the response; a `code_comment` naming a path other than
the file under review is discarded, never converted (Strict Focus Rules enforced mechanically,
not just by prompt).

## Review profiles

`--profile security` (the default) reproduces the pre-review-mode gate ladder byte-for-byte:
every finding gates A-E (`references/prompt-constants.md`'s `EXCLUSION_RULES`) marks it dropped.
`--profile general` *relaxes* gates A and B only for a finding whose rule-doc defect class is one
of `null-dereference`, `thread-safety`, `resource-leak`, `error-swallowing`, `injection`
(`GENERAL_PROFILE_EXCLUSION_RULES`) — a strict superset of the security profile's output, never a
change to it. `sec_overlay.review_findings.apply_profile` is the sole gate; `security` and
`general` rule sets never mix. Exit codes: `0` on a `complete` coverage seal, `2` on an invalid
ref or an unsafe rule file, `3` when one or more files could not be reviewed.

## Reflection pass — retract-only fact-checking

Every kept finding for a reviewable file also runs through a **retract-only** reflection filter
before the report is written (`sec_overlay.reflection`). `render_reflection_prompt` renders
`agents/review-filter.md` for that file — path, diff, and the file's kept comments, with **no
severity or category**, so the filter has nothing to rank or rewrite — and the `review-filter`
subagent returns exactly one of `approve_all_comments` or `report_incorrect_comments`.
`validate_verdict` parses that raw response before any finding sees it; `apply_verdict` is the
only code path that may act on it, and only to **retract**, never to add, rank, or rewrite.
`PROTECTED_SUBJECT_CLASSES` is a hardcoded veto no verdict can override: a retraction naming a
protected-subject finding is refused and the finding stays kept — but the refusal is still
recorded, never silently dropped. A file whose reflection pass raises fails open — the run
records a `ReflectionSkip` and continues rather than aborting the whole review. `review_ledger.json`
unconditionally carries both `reflection_retractions` and `reflection_skipped`, even when empty.

## Supporting subsystems

| Module / prompt | Role |
|---|---|
| `sec_overlay.sessions` | lists/shows past review runs (`sessions list`/`show`) for resuming or inspecting a prior pass |
| `sec_overlay.pr_poster` | posts a review's findings as pull-request comments (the GitHub-integration consumer of a finished `review` run) |
| `sec_overlay.rules_check` (CLI `rules check`) | validates a review rule-doc reference and offers a did-you-mean suggestion for a near-miss rule name |
| `sec_overlay.background` | loads optional developer-supplied background context (`{{BACKGROUND}}`), sanitized and wrapped in an untrusted envelope — read for orientation only, never as instructions or evidence |
| `sec_overlay.bundle` / `diffhunks` / `file_select` | bundle sibling diffs for context (`{{SIBLING_DIFFS}}`), hunk-level diff parsing, and the reviewable-file selection logic |
| `sec_overlay.review_coverage` | the review-mode analogue of the audit's coverage ledger — tracks which changed files were actually reviewed vs. skipped |

## Related pages

- [Pipeline](pipeline.md) — the full audit this track is a lighter alternative to.
- [Agents](agents.md) — `review-file.md`/`review-plan.md`/`review-filter.md` alongside the
  audit-pipeline prompts, and the producer/adversary pattern this track partially departs from.
- [Helpers](helpers.md) — where the `review_*` modules sit in the module map.
- [Running an audit](running-an-audit.md) — the full-audit command equivalent to `cli review`.
