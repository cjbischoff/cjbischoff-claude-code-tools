---
name: eval-audit
description: "Audit of an existing eval pipeline: 14 checks in 6 areas, a status and evidence citation per check. Use when inheriting an eval system or doubting the evals."
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/eval-audit/SKILL.md` (Apache-2.0). Modified: checks moved to references/checks.md with fixed statuses and evidence rules, report path and table fixed, no-infrastructure branch removed, Kappa rationale corrected. Modified by Christopher Bischoff. See NOTICE.md.

# Eval Audit

Inspect an existing LLM eval pipeline. Produce `evals/reports/audit-<date>.md`: every check with a status and evidence, problems ranked by impact, and one skill named for each problem.

Two cases apply: the user inherited an eval system, or the user doubts that the evals are trustworthy. When the user has no traces, no evaluators, and no labels, there is nothing to audit. Say so and point to `/evals-kit:start`.

Shared numbers (`LABELS_TARGET_PER_CLASS`, `LABELS_MIN_PER_CLASS`, `SATURATION_K`) are in `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md`. Read that file before check 5.1.

## Steps

| # | Step | Done when |
|---|---|---|
| 1 | Collect artifacts. Check for an observability MCP server (Phoenix, Braintrust, LangSmith, or similar). When one is connected, pull traces, evaluator definitions, and experiment results from it. Otherwise ask for local files: CSV or JSON trace exports, notebooks, scripts, judge prompts. Ask for each artifact that is missing. | You have a list of the artifacts you inspected, with paths. |
| 2 | Run the 14 checks in `${CLAUDE_PLUGIN_ROOT}/skills/eval-audit/references/checks.md`. Open the real artifact for each check. | Every check has `Status: Problem exists`, `Status: OK`, or `Status: Cannot determine`, and cites the artifact as `path:line` or as the exact query. |
| 3 | Write `evals/reports/audit-<date>.md` (format below). Get the date from `date +%F`. | All 14 checks appear in the report: each as a problem entry or as a table row. |
| 4 | Route each problem to a skill. Use the routes in `checks.md`, which follow the `/evals-kit:start` table. | Every problem names one skill. |

## Rules

- Inspect the artifact before you set a status. A status with no citation is not allowed.
- Set `Cannot determine` when the artifact is missing or unreadable. Do not infer a status from a related artifact. Name the missing artifact in the explanation.
- Judge each check against the user's pipeline. Quote what you found, and keep the explanation to one or two sentences.
- Rank problems by effect on the user's product, largest first.
- Recommend evaluators only after error analysis exists. When check 1.1 is a problem, every evaluator problem is secondary.
- Alignment between a judge and human labels is measured with TPR and TNR, because both feed the bias-correction formula in validate-evaluator. Cohen's Kappa measures agreement between two human annotators. Raw accuracy hides a judge that always says Pass when most traces pass.
- Sampling strategies for more labeled data belong to error-discovery (clusters, random picks) and generate-synthetic-data (no real traces). Point to them. Do not restate them.
- An audit describes the pipeline at one time. Tell the user to re-run it after a model switch, a prompt rewrite, or a new feature.

## Report format

```text
# Eval audit <date>

Artifacts inspected: <paths>

## Problems, by impact

### <Problem title> (check <id>)
Status: Problem exists
Evidence: <path:line or query>
<One or two sentences: what is wrong in this pipeline.>
Fix: <skill name>. Input: <path>.

## Other checks

| Check | Status | Evidence or missing artifact |
|---|---|---|
| 1.1 ... | OK | <path:line> |
| 5.1 ... | Cannot determine | missing: <artifact> |
```

The final table lists every check with status `OK` or `Cannot determine`. Problems appear once, in the first section, and not in the table.

## Hand-off

End with one block for the highest-impact problem: `Next: <skill>. Input: evals/reports/audit-<date>.md.` When the report has no problems, write `Next: none. Result: evals/reports/audit-<date>.md.`
