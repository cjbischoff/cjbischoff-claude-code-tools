---
name: write-judge-prompt
description: "LLM-judge prompt for one subjective failure mode, binary Pass/Fail, few-shot from the training split only. Use when the failure mode needs interpretation and code cannot decide it."
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/write-judge-prompt/SKILL.md` (Apache-2.0). Modified: split before few-shot, train-only example rules with borderline handling, judge model rule, meta.json artifact, confirmation gate, vendor-neutral output text. Modified by Christopher Bischoff. See NOTICE.md.

# Write a judge prompt

A judge is one LLM prompt that returns Pass or Fail for one failure mode. One judge checks one thing. `<fm>` is the failure mode `id` in `evals/taxonomy/taxonomy.json`.

Read `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md` for the judge model rule. Do not copy its values into other files.

If a keyword, pattern, or API call could decide the failure mode, use write-code-eval instead. Build a judge only when the rule needs interpretation.

If the prompt never asked for the behavior, add the instruction to the pipeline prompt first. A judge can still guard a critical requirement after that.

## Steps

### 1. Check the inputs

- `evals/labels/<fm>.split.json` must exist. If it is missing, go to build-review-interface step 5. Few-shot examples come after the split, never before.
- `evals/taxonomy/taxonomy.json` must mark the failure mode `evaluator: judge`. If it says `code`, go to write-code-eval. If it is `null`, ask the user which one fits and write the answer there.

Done when: `split.json` exists and the failure mode has `evaluator: judge`.

### 2. Write the four components

Write the prompt with these four parts, in this order: task and criterion, Pass and Fail definitions, few-shot examples, output format. `references/four-components.md` gives the rules and a full example. Write the first two parts now and leave the third for step 3.

Mark where the evaluated fields go with named placeholders in double braces, for example `{{input}}` and `{{output}}`. Pass the judge only the fields it needs (see the table in the reference).

Done when: all four parts are present in `evals/judges/<fm>.md`.

### 3. Pick the few-shot examples

Pick examples from the `train` ids in `split.json` only. Read each label and its `borderline` flag from `evals/labels/<fm>.jsonl`.

- At least one clear Pass: label Pass, `borderline` false.
- At least one clear Fail: label Fail, `borderline` false.
- At least one borderline case: `borderline` true.
- If `no_borderline` is true in `split.json`, use clear cases only and tell the user there was no borderline case to teach nuance.
- Three or four examples are typical.

Write each critique from the human's note on that label. The critique must agree with the human label and cite concrete evidence from the trace. Keep the ids in a list now. Write them to `fewshot_ids` in `meta.json` at step 5.

Done when: every example id is in `train`. Check each id against the `train` list. Zero ids come from `dev` or `test`.

### 4. Choose the judge model

Apply this rule:

1. Start with the most capable model available to the user. Prefer a different model family from the task model, to limit self-preference bias.
2. Record the exact provider model id. Do not write an alias or a date pattern.
3. Optimize cost after calibration, not before.

Done when: the user agreed to one exact model id.

### 5. Set the output format and run one sample

Set the judge output to this object, critique first:

```json
{"critique": "<detailed assessment>", "result": "Pass or Fail"}
```

Use the provider's schema enforcement (structured output or a tool definition) when it exists. Otherwise write the schema into the prompt.

Print this gate, fill in the values, and stop. Continue only when the next user message says yes.

```text
GATE G4: run the judge on one training trace
Runs:    <how the judge is called: framework command or one model call>
Against: <exact judge model id>
Calls:   1 judge call (estimated; basis: one trace from train)
Cost:    unknown (no price is known to the plugin)
Proceed? (yes/no)
```

After yes, run the judge on one `train` trace that is not a few-shot example. Check that the output parses against the schema. If it does not, fix the prompt and run again (one more gate).

Write `evals/judges/<fm>.meta.json`:

```json
{
  "failure_mode": "<fm>",
  "kind": "judge",
  "judge_model": "<exact model id>",
  "task_model": "<model id of the pipeline, if known>",
  "evaluator_sha256": "<sha256 of evals/judges/<fm>.md>",
  "fewshot_ids": ["<id>", "<id>", "<id>"]
}
```

Get the hash with `shasum -a 256 evals/judges/<fm>.md`. Recompute it after any edit to the prompt.

If the run is non-interactive (`claude -p`), no answer arrives, so the gate means no. Write the prompt and `meta.json`, print the command to run the sample later, and state that the sample did not run.

Done when: the sample output parses against the schema (or the user was told it did not run) and `meta.json` exists with `judge_model`.

## Hand-off

Print one block:

```text
Next: validate-evaluator. Input: evals/judges/<fm>.md
```

The judge is not trusted until validate-evaluator measures its TPR and TNR on dev.

## References

- `references/four-components.md`: the four parts, the field table, and an example prompt.
