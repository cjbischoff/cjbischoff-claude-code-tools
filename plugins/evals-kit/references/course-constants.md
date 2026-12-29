# Course constants

This file is the single source for every number that more than one skill or script uses. A script
keeps the same constants in a named block. `tests/test_skills.py` fails when this file and a
script disagree. Change both in one commit.

Table rules: the first column is the exact constant name in backticks. The second column is the
value as a plain Python literal. A test reads these two columns.

## Constants

| Constant | Value | Basis |
|---|---|---|
| `LABELS_TARGET_PER_CLASS` | 50 | Target is 50 Pass and 50 Fail labels per failure mode (100 labels). Upstream sources agree on about 50 per class. A split of 50 per class gives test 20, dev 22, train 8. With 20 test traces per class and p_obs treated as known, the delta-method CI width is 0.36 to 0.42, already wide. |
| `LABELS_MIN_PER_CLASS` | 30 | Chosen, not cited. 30 per class gives 12 test traces per class, so one miss moves a rate by 8.3 points. At 20 labels per class, test holds 8 per class, steps are 12.5 points, and a target above 90% cannot be measured. Rare failure: reach 30 by targeted sampling, then accept warnings. Below 30, `evalstats.py split` refuses unless `--allow-small`. |
| `SPLIT_TRAIN` | 0.15 | Share of each class in train. Few-shot examples come from train only. |
| `SPLIT_DEV` | 0.45 | Share of each class in dev. Prompt and remedy tuning use dev only. |
| `SPLIT_TEST` | 0.40 | Share of each class in test. Never used to tune. Rounding: `n_test = round_half_up(0.40 n)`, `n_train = round_half_up(0.15 n)`, `n_dev = n - n_test - n_train`. |
| `REALISM_MIN` | 3 | Keep synthetic queries scored 3, 4, or 5 of 5. One value serves every skill. RAG duplicate-fact risk is handled by the uniqueness check, not by this threshold. |
| `TPR_TNR_FLOOR` | 0.80 | Both TPR and TNR must reach 0.80 on dev. Test is never used to tune. |
| `SATURATION_K` | 20 | Chosen. Used only in error-discovery step 6: one full fresh batch of this size with no new failure mode means saturation. Untested. |
| `BOOTSTRAP_N` | 2000 | Default number of bootstrap resamples for `evalstats.py ci`. |
| `WILSON_Z` | 1.96 | z value for the 95% Wilson score interval. |
| `BOOTSTRAP_MIN_DENOM` | 0.000001 | Same as 1e-6. A bootstrap resample with TPR + TNR - 1 at or below this value is dropped and counted. |
| `BOOTSTRAP_MAX_DROPPED` | 0.5 | Chosen. `evalstats.py ci` exits 3 when more than this share of resamples is dropped, because the interval no longer describes the estimator. |
| `MIN_BORDERLINE_FOR_TRAIN` | 3 | Chosen. With this many borderline labels or more, `split` puts at least one borderline id in train (one each in train, dev, and test when possible). With fewer, `no_borderline` is true. |
| `CI_LOWER_PERCENT` | 2.5 | Lower bootstrap percentile, nearest-rank. |
| `CI_UPPER_PERCENT` | 97.5 | Upper bootstrap percentile, nearest-rank. |
| `MAX_LINE_BYTES` | 1048576 | Chosen. A JSONL line over 1 MiB is rejected before parsing, exit 1. |

## Rules

**Order.** Label, then split, then few-shot from `train` only. The split runs at the end of
labeling (build-review-interface step 5).

**Spectrum bias.** Ids that reached the labeler as `suggestion` or `breadth` never enter test.
LLM-proposed traces over-represent the agent's own taxonomy, so they would bias TPR and TNR.

**Corrected rate.** theta = (p_obs + TNR - 1) / (TPR + TNR - 1), clipped to 0..1. Pass is the
positive class.

## CI guidance

Let d = TPR + TNR - 1. TPR is measured on true Pass traces. Then |d(theta)/d(TPR)| = theta / d
and |d(theta)/d(TNR)| = (1 - theta) / d. TPR dominates when theta is above 0.5 (Pass is common).
TNR dominates when theta is below 0.5. The comparison assumes TPR close to TNR and equal class
sizes in the test set.

Skill text: "Improve the rate on the class that is more common in production (TPR when the pass
rate is above 0.5, TNR otherwise). Check with `evalstats.py ci`."

Two widths are quoted. They are delta-method values for 20 test traces per class, p_obs treated
as known, TPR = TNR = 0.85:

- p_obs 0.80: CI width 0.416.
- p_obs 0.30: CI width 0.364.

## Judge model

1. Start with the most capable model available to the user. Prefer a different model family from
   the task model, to limit self-preference bias. Record the exact model id in `meta.json`.
2. The "change model" remedy applies only when the current judge is not the most capable model
   available.
3. Otherwise skip that remedy and apply the other remedies in order.

Cost optimization comes after calibration.
