> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/validate-evaluator/SKILL.md` (Apache-2.0). Modified: remedies put in a fixed order, judge-model rule added, code-check remedies added, 90% target dropped. Modified by Christopher Bischoff. See NOTICE.md.

# Remedies for a missed floor

Use this file at validate-evaluator step 4, when TPR or TNR on dev is below `TPR_TNR_FLOOR` (a named constant, loaded by SKILL.md). Work on dev only. Never read test traces, test predictions, or test labels while you apply a remedy.

## Inspect the disagreements first

List every dev trace where the evaluator and the human label differ. Read each one.

| Disagreement | Evaluator | Human | Likely cause |
|---|---|---|---|
| False Pass | Pass | Fail | The evaluator is too lenient. The Fail definition misses this case. |
| False Fail | Fail | Pass | The evaluator is too strict. The Pass definition misses this case. |

A low TPR means many False Fail rows. A low TNR means many False Pass rows. Start with the metric that is below the floor. When both are below, start with the one with more disagreements.

When many disagreements look like label errors, stop and tell the user. Do not edit labels in this skill. A relabeled assigned id fails `evalstats.py check` (exit 1) and the script never moves it to another set.

## Remedy order for a judge

Apply one remedy at a time. After each one, run the judge on dev again and measure again. Stop at the first remedy that meets the floor.

1. **Tighten the criterion and the definitions.** Rewrite the Pass and Fail definitions so they cover the disagreements. Add an explicit rule for each edge case you found. Keep one failure mode per judge.
2. **Replace the few-shot examples.** Choose examples from `train` only. Swap in `train` cases with `borderline: true` that resemble the disagreements. Update `fewshot_ids` in `meta.json`. Never use a dev or test id.
3. **Split the failure mode in two.** When both rates stay below the floor, the criterion holds more than one idea. Split it into smaller checks. Each new failure mode needs its own labels, its own split, and its own validation. Hand off to build-review-interface (labeling mode).
4. **Change the judge model.** Apply this remedy only when the current judge is not the most capable model available to the user. When it is, skip this remedy and say so. Record the new exact model id in `meta.json`.

Judge model choice, from the first judge onward: start with the most capable model the user can use. Prefer a different model family from the task model, because a model can favor its own outputs. Cost optimization comes after calibration.

## Remedy order for a proxy code check

1. **Tighten the rule.** Change the pattern, parser, or comparison to cover the disagreements. Run the known-pass and known-fail cases again.
2. **Add a field.** Read a trace field the rule ignored.
3. **Split the failure mode in two.** Same as the judge case.
4. **Switch to a judge.** When no rule can decide the failure mode, hand off to write-judge-prompt. The new judge starts at step 1 of this skill.

## Patterns by symptom

| Symptom | Remedy |
|---|---|
| TPR and TNR both below the floor | Remedy 1, then 2, then 3, then 4. |
| One rate below the floor, the other above | Inspect that rate's disagreements. Apply remedy 1 or 2 for that case only. |
| Both rates stay below the floor after remedy 3 | Stop. Go to validate-evaluator step 5. |
| Errors concentrate in one kind of input | Add `train` borderline cases of that kind (remedy 2). |
| Labels look inconsistent | Tell the user. The rubric may need work before more validation. |

## Fresh test set

After step 6 opens the test set, any change to the evaluator uses it up. The change can be a prompt edit, a few-shot swap, a model change, or a code edit. The script exits 4 on a second test run with a different evaluator hash. To measure again: collect new labels, run `split --fresh-test`, redo these remedies on dev, then open the new test set once.
