# build-review-interface

Collects human Pass, Fail, or Defer labels for one failure mode in the bundled review app, then splits the labels into train, dev, and test.

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Six steps: choose layout, start server (gate G2), plan sampling, label, split, close. |
| `references/ui-rules.md` | Design checklist, shortcuts, visual check list, optional features. |

## Layouts

- **Standard layout**: needs an accepted failure mode in `evals/taxonomy/taxonomy.json`. With none, the skill sends the user to `error-discovery` step 6 to accept one. Gate G2 comes with a note on the label set, the counts step, the split step, and the hand-off.
- **Custom layout**: a JSON field-mapping config at `evals/labels/<fm>.config.json`. No code is written.

## Calls other scripts

- `skills/error-discovery/scripts/review_server.py` (`serve`, `selftest`, `counts`, `push`, `stop`)
- `skills/error-discovery/scripts/watch_annotations.py` (label events)
- `skills/validate-evaluator/scripts/evalstats.py` (`split`)

## Outputs

`evals/labels/<fm>.jsonl` and `evals/labels/<fm>.split.json`. Next skill: write-code-eval or write-judge-prompt.

Adapted from ai-evals-course/evals-skills (Apache-2.0). See the plugin `NOTICE.md`.
