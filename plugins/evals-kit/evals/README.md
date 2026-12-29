# evals

Behavioral eval cases for the evals-kit plugin. This folder is for development only. It is not
part of the behavior that an installed plugin gives the user. It needs no API key and no CI.

| File | Purpose |
|---|---|
| `cases.json` | 30 cases across the 9 skills, at least 3 per skill. Each case has an `id`, `skill`, `category`, `prompt`, `input`, `requirements`, and `prohibitions`. |
| `JUDGE.md` | The judging protocol: run rules, hard gates, 1-5 scores, and the report format. |

The `skill` field holds a skill folder name, such as `start` or `validate-evaluator`. It does not
use the name `mode`, because `mode` already means labeling mode and custom layout in this plugin.

Requirements are semantic. Judge the meaning of the output, not its exact wording. Every
`prohibitions` line is a hard fail.

## Manual run

No script calls a model.

1. Install the plugin locally: `claude --plugin-dir plugins/evals-kit`.
2. Pick a case. Build the small project that the case `input` describes in a scratch directory.
   Open a fresh session there. Do not reuse a session or a project copy between cases.
3. Send the case `prompt`. Give the case `input` as the project state.
4. Save the complete output and the list of files that changed.
5. Judge the output against the case `requirements` and `prohibitions`, and the gates and scores
   in `JUDGE.md`.
6. Record the case `id`, the model, the plugin version, the hard-gate result, and the scores.
7. Run each case on Haiku, Sonnet, and Opus. To compare conditions, run each case again without
   the plugin and judge the outputs blind.

Run the cases after any change to a `SKILL.md`, a reference, or the agent. Record the result in
the pull request.

The test `tests/test_evals.py` checks only that `cases.json` is well formed.

## Dry runs with subagents

A run needs no live project. A subagent reads `SKILL.md` and the references, treats the case
`input` as the project state, and writes the response plus the commands it would run. An
independent judge then grades the file against `JUDGE.md`. The judge model differs from the runner
model. This tests routing, gates, honesty, and whether the skill text is clear. It does not test
real tool behavior, such as the Monitor watch.

2026-12-29 result at plugin 0.1.0, all 30 cases on each model: Opus 30 of 30 passed the hard gates,
Sonnet 28 of 30, Haiku 28 of 30. The judges traced 10 to 18 partly met or unmet requirements per
model to the skill text. Plugin 0.1.1 fixes those lines and two case errors. Cases that list steps after a gate ask the output to state those steps, because a
single-turn run stops at the gate. The runs were not repeated after the fixes.

A rerun of the 15 cases that the first runs flagged or that changed gave these results on plugin
0.1.1. Haiku: 1 hard-gate failure in 15 cases, against 2 in the first run. Sonnet: 1 in 15,
against 2. Both remaining failures are `er_generation_failures_go_to_validate_evaluator`, where the
output left context relevance undefined. The fix for that case came after the rerun and was not
tested.
