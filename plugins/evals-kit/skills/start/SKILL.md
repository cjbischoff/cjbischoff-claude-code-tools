---
name: start
description: "Course map for evals-kit. Names the next skill for the user's situation."
disable-model-invocation: true
argument-hint: "[situation]"
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/evals-start/SKILL.md` (Apache-2.0). Modified: rewritten as a user-invoked router with artifact-based rows, a labeling route, and no sibling-pointer prose. Modified by Christopher Bischoff. See NOTICE.md.

# Start

Find the one skill that fits the user's situation. Name it, say why, and load it. This file holds routing only. The workflow lives in the chosen skill.

The user's words, if any: $ARGUMENTS

## Routing table

| Signal in `evals/` or in the user's words | Skill |
|---|---|
| No `evals/traces/*.jsonl`, and the user has no data | `generate-synthetic-data` |
| Traces exist, `evals/taxonomy/taxonomy.json` is missing, or it holds no `accepted` failure mode | `error-discovery` |
| Taxonomy has accepted failure modes, no `split.json`, labels below the target | `build-review-interface` (labeling mode) |
| No `split.json`, labels at the target, or at the minimum with the user's early stop | `build-review-interface` step 5 (split) |
| `split.json` exists, taxonomy `evaluator` is `code`, no `meta.json` | `write-code-eval` |
| `split.json` exists, taxonomy `evaluator` is `judge`, no `meta.json` | `write-judge-prompt` |
| `meta.json` exists (`kind: judge`, or `kind: code` with `exact: false`), no `evals/reports/validate-<fm>.json` | `validate-evaluator` |
| `meta.json` has `kind: code` and `exact: true` | None. The check needs no validation. |
| The user has an eval pipeline of their own | `eval-audit` |
| The system retrieves documents, then generates | `evaluate-rag` |

`<fm>` is a failure mode `id` from `taxonomy.json`. The label target and minimum are `LABELS_TARGET_PER_CLASS` and `LABELS_MIN_PER_CLASS` in `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md`.

A judge or a code check comes only after labels and a split exist. When the user asks for one earlier, name the missing step first.

Rows are mutually exclusive for each failure mode. An artifact row matches only when the artifacts named in later rows are absent. For example, a `meta.json` rules out both write rows. The last two rows match the user's words, not artifacts. Apply them only when the user states them.

## Steps

| # | Step | Done when |
|---|---|---|
| 1 | List `evals/`. Read `taxonomy.json`, each `<fm>.split.json`, and each `<fm>.meta.json`. For label counts, run `python3 ${CLAUDE_PLUGIN_ROOT}/skills/error-discovery/scripts/review_server.py counts --labels evals/labels/<fm>.jsonl`. Skip this step when `evals/` is absent. | One sentence names the state. |
| 2 | Match one row. Ask one question when two rows match. Ask which failure mode to work on when failure modes sit in different states. | One skill is chosen. |
| 3 | Tell the user the skill and the reason in one or two sentences. Add the missing step when the user asked for a later one. Load the skill with the Skill tool. | The skill is loaded, or the user has answered. |

In a non-interactive run (`claude -p`), no answer arrives. Print the question and stop. Do not guess a row.
