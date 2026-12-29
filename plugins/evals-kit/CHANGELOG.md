# Changelog

This file follows the [Common Changelog](https://common-changelog.org) format.

## 0.1.1 - 2026-12-29

### Fixed

- Route a taxonomy with no accepted failure mode to `error-discovery`, and say that labels and a split come before a judge or a code check.
- Print gate G1 with the pipeline command in a non-interactive `generate-synthetic-data` run, and skip the hypothesis question when the user already agreed the dimensions.
- Name the temporary files that `error-discovery` pushes, under `evals/taxonomy/`, so a run never writes outside `evals/`.
- Keep the chosen few-shot ids in a list until `write-judge-prompt` writes `meta.json`.
- Show the `reindex` id in the `evaluate-rag` gate G3 example.
- Tell the user the label set, the counts step, the split step, and the hand-off at gate G2 in `build-review-interface`, and point a missing accepted failure mode to `error-discovery` step 6.
- Write `queries.jsonl` with `kept` set to `null` when a non-interactive `generate-synthetic-data` run skips realism scoring.
- Always state the context relevance definition in `evaluate-rag`, even when the column is left out.
- Let `start` give a reason of one or two sentences, so it can name the step that comes before a judge or code check.
- Reword four eval cases so a correct single-turn answer can meet them: they now ask the output to state what it does after the gate, not to do it.
- Fix two eval cases: the G2 gate no longer expects a browser to open, and the context relevance case no longer contradicts itself.

## 0.1.0 - 2026-12-29

_Initial release._

### Added

- Add the evals-kit plugin scaffold: manifest, README, maintainer manual, `NOTICE.md`, `UPSTREAM.md`, and the Apache-2.0 `LICENSE`.
- Add nine skills, adapted from `ai-evals-course/evals-skills` at `80d5f7b`: `start`, `generate-synthetic-data`, `error-discovery`, `build-review-interface`, `write-code-eval`, `write-judge-prompt`, `validate-evaluator`, `eval-audit`, and `evaluate-rag`. Each derived file carries the Apache-2.0 change notice.
- Add per-failure-mode Pass, Fail, and Defer labeling to `build-review-interface`, and a `start` route for a taxonomy that needs labels.
- Add `references/course-constants.md`, the single source for label targets, split ratios, the realism threshold, the TPR and TNR floor, and the bootstrap size.
- Add the `depth-scanner` agent, a read-only subagent that scans traces for a failure mode and returns suggestions as JSON.
- Add stdlib scripts: `evalstats.py` (split, check, metrics, correct, confidence interval), `tuples.py` (seeded tuple draw), `review_server.py` with `render.py`, `cluster.py`, and the app assets (local review and labeling server), and `watch_annotations.py` (annotation and label watch for the Monitor tool).
- Add confirmation gates G1 to G4 for pipeline runs, the review server, re-indexing, and paid calls.
- Add pytest and Node test suites, 30 development-only eval cases with a judging protocol, and a GitHub Actions workflow that runs both suites.

### Fixed

- Serve review app assets from a fixed name-to-path map, so a request name is never joined into a file path.
