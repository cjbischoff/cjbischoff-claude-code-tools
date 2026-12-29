# Changelog

This file follows the [Common Changelog](https://common-changelog.org) format.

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
