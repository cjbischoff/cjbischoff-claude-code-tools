# validate-evaluator scripts

`evalstats.py` computes every statistic the evaluator workflow needs. Python 3.11+, standard library only, no network. Pass is the positive class. It is also called by `build-review-interface` (step 5, `split`) and `write-code-eval` (step 4, `metrics --split dev`).

## Subcommands

| Subcommand | Arguments | Result |
|---|---|---|
| `split` | `--labels L --out S [--seed 42] [--allow-small] [--fresh-test]` | Creates or extends `S`. Prints counts per class, set, and stratum. |
| `check` | `--labels L --splitfile S` | Exit 0 when every assigned id still carries its label. |
| `metrics` | `--split dev\|test --splitfile S --labels L --preds P --evaluator E [--json]` | TPR, TNR, TP/FN/TN/FP, Wilson 95% intervals. `--split test` writes `<fm>.state.json` with `sha256(E)`. |
| `correct` | `--tpr X --tnr X --p-obs X` | Corrected rate theta, clipped to 0..1. |
| `ci` | `--labels L --splitfile S --test-preds P --prod-preds Q --evaluator E [--n-boot 2000] [--seed 0]` | JSON with `theta`, `lo`, `hi`, `p_obs`, `n_prod`, `n_boot`, `n_dropped`, `seed`. |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | ok |
| 1 | data error: unknown label, bad JSON, line over `MAX_LINE_BYTES`, duplicate or missing prediction id, missing class, a class below `LABELS_MIN_PER_CLASS`, no eligible test id in a class, relabeled assigned id |
| 2 | usage |
| 3 | statistics undefined: TPR + TNR - 1 at or below 0, or more than half the bootstrap resamples dropped |
| 4 | test set already opened with a different evaluator hash |
| 5 | split locked: the test set is open and `--fresh-test` is absent |

Every error prints one line to stderr.

## Behavior to know

- Labels resolve last line wins per trace id. `Defer` is excluded. One labels file holds one failure mode.
- The split is 15/45/40 per class by largest remainder across (label, borderline) strata. Ids from `source: suggestion` or `breadth` never enter test. A short test quota proceeds, writes `test_short`, and warns with the actual n.
- `split` on an existing file keeps every assigned id and places only new ids. It exits 1 when an assigned id was relabeled or lost its label.
- `--fresh-test` needs an existing split and an open test set. It moves old test ids to dev, draws the new test set from ids never assigned, appends the old entry to `test_history`, and clears the lock. It exits 1 when no unassigned id is eligible.
- `ci` needs the test set to be open (run `metrics --split test` first) and checks the evaluator hash like `metrics`.
- `ci` resamples the test pairs per human class and redraws the production predictions each time, so p_obs varies per resample.

## Tests

`uv run python3 -m pytest plugins/evals-kit/tests/test_evalstats.py -q`
