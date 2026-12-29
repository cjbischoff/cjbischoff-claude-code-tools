> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/validate-evaluator/SKILL.md` (Apache-2.0). Modified: steps 7 and 8 merged, bootstrap rewritten as evalstats.py with a resampled production pass rate, judgy dropped, lever guidance corrected. Modified by Christopher Bischoff. See NOTICE.md.

# Corrected pass rate

Use this file at validate-evaluator step 7. A judge's raw pass rate on production traces is biased by the judge's own errors. The correction removes that bias. The interval shows how far to trust the result.

## Formula (Rogan-Gladen)

```text
theta = (p_obs + TNR - 1) / (TPR + TNR - 1)
```

- `p_obs` is the share of unlabeled production traces the evaluator marked Pass.
- `TPR` and `TNR` come from the test set measurement.
- The result is clipped to 0..1.
- The formula is undefined when TPR + TNR - 1 is at or below 0. `evalstats.py correct` and `ci` exit 3 in that case.

Example: TPR 0.92 and TNR 0.88. A production sample of 500 traces holds 400 evaluator passes, so `p_obs` is 0.80. Then theta = (0.80 + 0.88 - 1) / (0.92 + 0.88 - 1) = 0.68 / 0.80 = 0.85. The true pass rate is about 0.85, not 0.80.

Assumption: TPR and TNR on production traces match the values from the test set. The skill has not tested this assumption for any system. A change in the kind of production traffic can break it.

## Run it

Gate G4 first. Then run the evaluator on a random sample of production traces and write `evals/reports/<fm>/preds-prod.jsonl`. Each line is `{"trace_id", "result": "Pass|Fail"}`.

```text
python3 ${CLAUDE_PLUGIN_ROOT}/skills/validate-evaluator/scripts/evalstats.py ci \
  --labels evals/labels/<fm>.jsonl --splitfile evals/labels/<fm>.split.json \
  --test-preds evals/reports/<fm>/preds-test.jsonl \
  --prod-preds evals/reports/<fm>/preds-prod.jsonl \
  --evaluator evals/judges/<fm>.md
```

Optional flags: `--n-boot` (default `BOOTSTRAP_N`) and `--seed` (default 0). The command prints `theta`, `lo`, `hi`, `p_obs`, `n_prod`, `n_boot`, `n_dropped`, and `seed`. Copy them into `corrected` in `evals/reports/validate-<fm>.json`.

The script checks the evaluator hash against `<fm>.state.json`. A mismatch exits 4: the evaluator changed after its test run, so its TPR and TNR no longer describe it.

## What the interval means

Each bootstrap resample does three things:

1. Draws the test pairs with replacement inside each human class. Class sizes stay fixed, so no class is empty.
2. Draws `n_prod` production predictions with replacement and recomputes `p_obs`. Holding `p_obs` fixed makes the interval too narrow.
3. Recomputes TPR and TNR, drops the resample when TPR + TNR - 1 is at or below 1e-6, and clips theta.

The interval is the 2.5th and 97.5th percentiles of the kept resamples. `n_dropped` counts the dropped ones. When more than half are dropped, the script exits 3. Past that point the interval no longer describes the estimator.

Report the rate with its interval in the form "<theta>, 95% interval <lo> to <hi>". Use the real numbers from the output. A small test set gives a wide interval, and the script prints that width.

## Which rate to improve

The sensitivity of theta to each rate depends on the true pass rate. Let d = TPR + TNR - 1.

- Change in theta per unit change in TPR: theta / d.
- Change in theta per unit change in TNR: (1 - theta) / d.

So TPR matters more when theta is above 0.5, and TNR matters more when it is below. The comparison assumes TPR close to TNR and equal class sizes in the test set.

Guidance: improve the rate on the class that is more common in production. That is TPR when the pass rate is above 0.5, and TNR otherwise. Check the effect with `ci` after the change.

These interval widths come from the delta method for one setup: 20 test traces per class, `p_obs` treated as known, TPR and TNR both 0.85. They are not general results.

| True setup | 95% interval width |
|---|---|
| `p_obs` 0.80 | 0.416 |
| `p_obs` 0.30 | 0.364 |

A change to the evaluator that raises either rate needs a fresh test set before the new rates count (see validate-evaluator, Fresh test set).
