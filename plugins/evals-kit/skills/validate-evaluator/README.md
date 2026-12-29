# skills/validate-evaluator/

The `validate-evaluator` skill. It measures one evaluator (an LLM judge or a proxy code check) against human labels for one failure mode. It reports dev and test TPR and TNR, gives a verdict, and can compute a corrected production pass rate with a bootstrap interval.

## Layout

```text
skills/validate-evaluator/
├── README.md              this file
├── SKILL.md               steps, exit-code actions, verdicts, gate G4 example, hand-off
├── references/
│   ├── remedies.md        what to change when dev TPR or TNR is below the floor
│   └── aggregate-rate.md  corrected pass rate, interval method, which rate to improve
└── scripts/
    └── evalstats.py       split, check, metrics, correct, ci (Python 3.11+, stdlib only)
```

## How it works

- The split is made at the end of labeling. This skill checks it, runs the evaluator on `dev`, and measures. It opens `test` once.
- A change to the evaluator after the test run uses up the test set. The script exits 4 on a second test run with a different evaluator hash, and exits 5 on a re-split. A fresh test set comes only from `split --fresh-test`.
- `evalstats.py` is also called by `build-review-interface` (step 5, split) and `write-code-eval` (step 4, dev metrics).
- Shared numbers (`TPR_TNR_FLOOR`, `LABELS_MIN_PER_CLASS`, `BOOTSTRAP_N`) live in `references/course-constants.md` at the plugin root.

## Attribution

Adapted from the `validate-evaluator` skill of `ai-evals-course/evals-skills` (Apache-2.0). See `NOTICE.md` and `UPSTREAM.md` at the plugin root.
