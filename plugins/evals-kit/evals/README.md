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
