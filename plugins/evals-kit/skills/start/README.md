# start

User-invoked router for the evals-kit course workflow. Run `/evals-kit:start` and the skill reads the `evals/` folder in the current project, matches one row of its routing table, and loads the next skill.

| File | Purpose |
|---|---|
| `SKILL.md` | The routing table and three steps. Routing only, no workflow. |

The skill sets `disable-model-invocation: true`, so it costs no context until the user calls it. A taxonomy with no accepted failure mode routes to `error-discovery`. A judge or a code check comes only after labels and a split exist, and the skill says so when the user asks earlier, in a reason of one or two sentences. It accepts an optional situation in words: `/evals-kit:start I have traces and no categories yet`.

Adapted from `evals-start` in ai-evals-course/evals-skills (Apache-2.0). See `NOTICE.md` at the plugin root.
