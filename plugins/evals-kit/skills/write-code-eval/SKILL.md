---
name: write-code-eval
description: "Code check for one objective failure mode (parse, pattern match, reference compare, tool-call schema). Use when code can decide the failure mode, before choosing a judge."
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/write-code-eval/SKILL.md` (Apache-2.0). Modified: adds exact versus proxy checks, a validation path for proxy checks, a no-framework default, and a keyword example moved from write-judge-prompt. Modified by Christopher Bischoff. See NOTICE.md.

# Write a code check

A code check is one test for one failure mode. It asserts what must hold for each trace, like a unit test. `<fm>` is the failure mode `id` in `evals/taxonomy/taxonomy.json`.

Read `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md` for `TPR_TNR_FLOOR`. Do not copy its value into other files.

## Two kinds of check

- **Exact**: the rule is the definition of the failure. Example: the output must parse as JSON. No human judgment is being approximated, so the check needs no validation.
- **Proxy**: the rule stands in for a human judgment. Example: a keyword list that approximates "asks about typical behavior". A proxy can be wrong, so it needs a measured TPR and TNR.

Decide the kind in step 1. Record it in step 4.

## Steps

### 1. State the rule

Write the rule in one sentence. List the trace fields or reference data it needs. If the rule needs interpretation, hand off to write-judge-prompt.

Done when: the rule is one sentence and names its fields.

### 2. Implement the check

Write the check in the project's language and eval framework. Return a result and a reason in the format that framework expects.

With no framework, write one standard-library function in `evals/judges/code/<fm>.<ext>`. In Python:

```python
def check(trace) -> tuple[bool, str]:
    """Return (True, reason) when the trace passes, else (False, reason)."""
```

Done when: the check runs on one trace and returns a reason.

### 3. Test the check

Test three groups: known passes, known failures, and borderline cases. Run the check on every available trace and list each miss. For a proxy check, compare against the human labels on `train` ids only. Dev and test ids stay unseen until step 4.

Done when: at least one case from each group passes. Every miss on the available traces is listed.

### 4. Record the kind

**Exact check.** Write `evals/judges/<fm>.meta.json`:

```json
{"failure_mode": "<fm>", "kind": "code", "exact": true, "evaluator_sha256": "<sha256 of the check file>"}
```

Get the hash with `shasum -a 256 <check file>`.

**Proxy check.** Needs `evals/labels/<fm>.split.json`. If it is missing, go to build-review-interface step 5.

1. Run the check on every `dev` id. Write `evals/reports/<fm>/preds-dev.jsonl`, one line per id: `{"trace_id": ..., "result": "Pass" or "Fail", "critique": <the reason>}`.
2. Run:

```text
python3 ${CLAUDE_PLUGIN_ROOT}/skills/validate-evaluator/scripts/evalstats.py metrics --split dev --splitfile evals/labels/<fm>.split.json --labels evals/labels/<fm>.jsonl --preds evals/reports/<fm>/preds-dev.jsonl --evaluator <check file>
```

3. Write `evals/judges/<fm>.meta.json` as above with `"exact": false`.

Do not run the check on `test` here. The test set opens once, in validate-evaluator.

Done when: the exact check has `meta.json` with `exact: true`. A proxy check has `meta.json` with `exact: false`, and its TPR and TNR print. Tell the user whether each rate is at or above `TPR_TNR_FLOOR`.

## Examples

| Failure mode | Possible check | Kind |
|---|---|---|
| Invalid output structure | Parse the output and check required fields | Exact |
| Missing or forbidden text | Match a string or pattern | Exact |
| Citation not in retrieved documents | Compare cited ids with retrieved ids | Exact |
| Bad tool call | Check arguments against the tool schema, or run the call in a safe test environment | Exact |
| Wrong value | Compare the output with a reference value | Exact |
| Coach suggests "general" questions | Keyword match on "usually", "typical", "normally" | Proxy |

Choose the check from the failure rule. Many failures that look subjective reduce to a keyword, a pattern, or an API call once the domain is clear. Try code first.

## Hand-off

Print one block.

- Proxy check: `Next: validate-evaluator. Input: evals/judges/<fm>.meta.json`
- Exact check: no next skill. State that the check needs no validation and stop. The start skill never routes an exact check to validation.
