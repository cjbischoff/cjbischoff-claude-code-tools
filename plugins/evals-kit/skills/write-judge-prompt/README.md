# write-judge-prompt

Writes a binary Pass/Fail LLM-judge prompt for one subjective failure mode. Few-shot examples come from the training split only.

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Five steps: check inputs, write the four parts, pick few-shot from train, choose the judge model, set the output format and run one sample (gate G4). |
| `references/four-components.md` | The four parts, what to pass to the judge, and an example prompt. |

## Requires

`evals/labels/<fm>.split.json` from build-review-interface step 5, and a taxonomy entry with `evaluator: judge`.

## Outputs

- `evals/judges/<fm>.md`: the judge prompt.
- `evals/judges/<fm>.meta.json`: exact judge model id, few-shot ids, prompt hash.

Next skill: validate-evaluator. Reads `references/course-constants.md` at the plugin root.

Adapted from ai-evals-course/evals-skills (Apache-2.0). See the plugin `NOTICE.md`.
