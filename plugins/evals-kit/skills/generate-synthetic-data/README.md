# generate-synthetic-data

Builds synthetic test inputs for an LLM pipeline from dimension tuples, then runs them through the pipeline to capture traces. It is the first step when the user has no traces.

| Path | Purpose |
|---|---|
| `SKILL.md` | Six steps, the gates G1 and G4, and the non-interactive path. |
| `references/prompts.md` | The prune, query, and realism prompts. |
| `scripts/tuples.py` | Draws tuples from `dimensions.json` without materializing the product. Written and tested separately. |

A non-interactive run builds the files and prints the pipeline command inside the gate G1 block. It writes `queries.jsonl` with `kept` set to `null`, because it skips realism scoring. Inputs: the user's failure hypotheses. Outputs: `dimensions.json`, `tuples.jsonl`, `queries.jsonl` in `evals/traces/synthetic/`, and `evals/traces/synthetic.jsonl`. The next skill is `error-discovery`.

Adapted from `generate-synthetic-data` in ai-evals-course/evals-skills (Apache-2.0). See `NOTICE.md` at the plugin root.
