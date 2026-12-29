# error-discovery

Runs error analysis on LLM traces with the user: the user reads and annotates, the agent turns the notes into failure modes, and the user accepts the result as `evals/taxonomy/taxonomy.json`.

| Path | Purpose |
|---|---|
| `SKILL.md` | The six steps, gates G2 and G4, the annotation watch, and the hand-off. |
| `references/review-loop.md` | Steps 4 to 6 in detail: coding notes, breadth, depth scans, the JSON shapes. |
| `references/ui-spec.md` | What the bundled review app shows. |
| `scripts/review_server.py` | The local review server and its `inspect`, `prepare`, `push`, `stop`, and `selftest` commands. Also used by `build-review-interface`. |
| `scripts/watch_annotations.py` | The annotation watch, started with the Monitor tool. |
| `scripts/render.py`, `scripts/cluster.py` | Safe trace rendering and clustering. Imported by the server. |
| `scripts/assets/` | The app files the server serves. |

The scripts are written and tested separately. The depth scan uses the `depth-scanner` agent in `agents/` at the plugin root. The next skill is `build-review-interface`.

Adapted from `error-discovery` in ai-evals-course/evals-skills (Apache-2.0). See `NOTICE.md` at the plugin root.
