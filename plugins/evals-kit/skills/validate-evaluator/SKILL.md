---
name: validate-evaluator
description: "Calibration of a judge or proxy code check against human labels: dev and test TPR and TNR, corrected production pass rate with a confidence interval, re-validation after a model or prompt change. Use when an evaluator exists and its scores need trusting."
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/validate-evaluator/SKILL.md` (Apache-2.0). Modified: split moved to label time, stats moved to evalstats.py, exit and fresh-test rules added, proxy code checks included, aggregate rate and re-validation made branches. Modified by Christopher Bischoff. See NOTICE.md.

# Validate Evaluator

Measure how well one evaluator agrees with human labels for one failure mode. The evaluator is an LLM judge (`evals/judges/<fm>.md`) or a proxy code check (`evals/judges/code/<fm>.<ext>`). `<fm>` is the failure mode id from `taxonomy.json`.

Shared numbers (`TPR_TNR_FLOOR`, `LABELS_MIN_PER_CLASS`, `BOOTSTRAP_N`) are in `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md`. Read that file before step 4. Do not copy its values into other files.

## Inputs

- `evals/labels/<fm>.jsonl` and `evals/labels/<fm>.split.json`. The split was made at the end of labeling (build-review-interface step 5). When `split.json` is missing, go to that step first.
- `evals/judges/<fm>.meta.json` and the evaluator file it names. A code check with `exact: true` needs no validation. Stop and say so.
- Positive class: Pass. TPR is the share of human Pass labels the evaluator also marks Pass. TNR is the share of human Fail labels the evaluator also marks Fail.

## The script

All statistics come from `${CLAUDE_PLUGIN_ROOT}/skills/validate-evaluator/scripts/evalstats.py`. Do not compute them by hand or write new code for them. Arguments below use `L` for the labels file, `S` for the split file, `P` for a predictions file, and `E` for the evaluator file.

| Command | Use |
|---|---|
| `split --labels L --out S [--seed N] [--allow-small] [--fresh-test]` | Create or extend the split. Run at label time. |
| `check --labels L --splitfile S` | Confirm every assigned id still has its label. |
| `metrics --split dev\|test --splitfile S --labels L --preds P --evaluator E [--json]` | TPR, TNR, TP, FN, TN, FP, Wilson 95% intervals. `--split test` records the evaluator hash in `<fm>.state.json`. |
| `correct --tpr X --tnr X --p-obs X` | Corrected rate, clipped to 0..1. |
| `ci --labels L --splitfile S --test-preds P --prod-preds Q --evaluator E [--n-boot N] [--seed N]` | Corrected rate with a bootstrap interval. |

Exit codes decide the next action. Report the one-line message the script prints to stderr.

| Exit | Meaning | Action |
|---|---|---|
| 0 | Ok | Continue. |
| 1 | Data error: duplicate id, unknown label, missing class, ids not in labels, relabeled assigned id, no eligible test id in a class, or a class below `LABELS_MIN_PER_CLASS` | Fix the data or label more. Never edit the split file by hand. Use `--allow-small` only when the user chooses to stop early. |
| 2 | Usage error | Fix the command. |
| 3 | Statistics undefined: TPR + TNR - 1 at or below 0, or more than half the resamples dropped | The corrected rate is undefined for this evaluator. Report the exit. Do not publish a corrected rate. |
| 4 | Test set already opened with a different evaluator hash | Stop. The evaluator changed after the test run. See Fresh test set. |
| 5 | Split locked: test set is open | Use `split --fresh-test` only for a fresh test set. |

## Steps

| # | Step | Done when |
|---|---|---|
| 1 | Run `check`. | Exit 0. |
| 2 | Run the evaluator on every `dev` id. A judge call needs gate G4 first (example below). A local code check needs no gate. Write `evals/reports/<fm>/preds-dev.jsonl`, one line `{"trace_id", "result": "Pass\|Fail", "critique"?}` per id. | One line per dev id. |
| 3 | Run `metrics --split dev --json`. Show TPR, TNR, the four counts, and the intervals. When the output warns about `test_short`, repeat the warning with its n. | The user has seen the numbers. |
| 4 | Both rates at or above `TPR_TNR_FLOOR`: go to step 6. Below on either: inspect every dev disagreement, apply the next remedy from `${CLAUDE_PLUGIN_ROOT}/skills/validate-evaluator/references/remedies.md`, and repeat steps 2 and 3. | The floor is met, or the user stops. |
| 5 | When the floor is not met, write `evals/reports/validate-<fm>.json` with `verdict: "uncalibrated"`. Offer three exits: narrow the failure mode, add labels with targeted sampling (the split extends without moving ids), or switch to a code check. Do not open `test`. | The report exists and the user chose one exit. |
| 6 | Open the test set once. Run the evaluator on every `test` id (gate G4 for a judge). Write `preds-test.jsonl`. Run `metrics --split test --json`. | One test measurement and one verdict. |
| 7 | Optional. See Corrected pass rate. | `validate-<fm>.json` holds `corrected`. |

### Step 6 verdict

| Test result | Verdict |
|---|---|
| Both rates at or above `TPR_TNR_FLOOR`, evaluator is a judge | `calibrated` |
| Both rates at or above `TPR_TNR_FLOOR`, evaluator is a proxy code check | `proxy` |
| Either rate below `TPR_TNR_FLOOR` | `uncalibrated_on_test` |

The test set is now used. Do not edit the evaluator and run it on `test` again. After `uncalibrated_on_test`, tell the user to follow Fresh test set.

Write `evals/reports/validate-<fm>.json`:

```json
{"failure_mode": "<fm>", "dev": {"tpr": 0, "tnr": 0, "tp": 0, "fn": 0, "tn": 0, "fp": 0},
 "test": {"tpr": 0, "tnr": 0, "tp": 0, "fn": 0, "tn": 0, "fp": 0}, "verdict": "calibrated"}
```

Copy the numbers from the `--json` output. Add `corrected` after step 7. Omit `test` before step 6.

### Gate G4 for a dev run

Print this, then stop until the user says yes:

```text
GATE G4: run the judge on the dev set
Runs:    <exact command or call>
Against: evals/judges/<fm>.md, model <exact model id>
Calls:   <N> LLM calls (estimated; basis: one call per dev id in <fm>.split.json)
Cost:    unknown
Proceed? (yes/no)
```

Use `Cost: unknown` unless the user states a price. In a non-interactive run (`claude -p`) a gate means "no". Build the files, print the command to run later, and never claim a step ran when it did not.

## Fresh test set

Any change to the evaluator after step 6 uses up the test set. The script enforces this: a second `metrics --split test` with a different evaluator hash exits 4, and `split` exits 5 once the test set is open.

1. Collect new labels (build-review-interface, labeling mode).
2. Run `split --fresh-test`. Old test ids move to dev. New test ids come only from ids never assigned.
3. Redo the remedies on dev (steps 2 to 4).
4. Repeat step 6 on the new test set.

## Re-validate

Re-run validation after any change to the judge prompt, the judge model, or the code check. Also re-run it when production intervals widen without a cause. A change after step 6 means dev can be re-measured at any time, but `calibrated` needs a fresh test set. Dev numbers alone never earn the verdict.

## Corrected pass rate

Step 7 applies only when the verdict is `calibrated` or `proxy`. Read `${CLAUDE_PLUGIN_ROOT}/skills/validate-evaluator/references/aggregate-rate.md` for the method, then:

1. Gate G4. Run the evaluator on production traces. Write `preds-prod.jsonl`.
2. Run `ci`. It checks the evaluator hash against `<fm>.state.json` and exits 4 on a mismatch.
3. Put `theta`, `lo`, `hi`, `p_obs`, `n_prod`, `n_boot`, `n_dropped`, and `seed` from the output into `corrected`.

Report the rate with its interval. A point estimate alone is not a result.

## Rules

- Use TPR and TNR. Raw accuracy and percent agreement hide a judge that misses every failure when Pass is common.
- Cohen's Kappa measures agreement between two human annotators. Use it for that and not for judge against human.
- Pin the exact model id of a judge in `meta.json`. A floating alias can change without notice.
- One domain expert labels, or two annotators label and resolve every disagreement before the split.
- Few-shot ids come from `train` only. A dev or test id in the prompt is leakage.
- Dev numbers are optimistic. Report test numbers as the result.

## Hand-off

End with one block:

- Verdict `calibrated` or `proxy`: `Next: none. Result: evals/reports/validate-<fm>.json.`
- Verdict `uncalibrated` or `uncalibrated_on_test`: `Next: <write-judge-prompt, build-review-interface, or write-code-eval, as the user chose>. Input: evals/reports/validate-<fm>.json.`
