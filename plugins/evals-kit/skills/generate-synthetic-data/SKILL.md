---
name: generate-synthetic-data
description: "Synthetic test inputs for an LLM pipeline, built from dimension tuples and run to capture traces. Use when no real traces exist, real traces are sparse, or a failure hypothesis needs stress inputs."
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/generate-synthetic-data/SKILL.md` (Apache-2.0). Modified: code draws the tuples, a confirmation gate guards the pipeline run, file formats and a hand-off are added, and real-data sampling moved to error-discovery. Modified by Christopher Bischoff. See NOTICE.md.

# Generate Synthetic Data

Build test inputs that cover where an LLM pipeline is likely to fail. Run them through the pipeline to get traces for `error-discovery`.

## When to use it

Use this skill in one of three cases:

- The user has no traces.
- The user has some traces, but they miss query types. Read them first and pick dimensions that fill the gaps.
- The user has a failure hypothesis and needs inputs that stress it.

Use real data instead when no one can judge whether a synthetic input is realistic, when the content is domain-specific (legal filings, medical records), or when the language is low-resource. An LLM misses structure in all three cases. For many real traces, `error-discovery` samples them directly.

## Files

All files sit in `evals/traces/synthetic/`. Formats:

- `dimensions.json`: `{"schema_version": 1, "dimensions": [{"name": str, "values": [str]}]}`
- `tuples.jsonl`: one `{"tuple_id": "t-<index>", "values": {<dimension>: <value>}}` per line.
- `prune.json`: a JSON list of tuple ids the user or the LLM rejected.
- `queries.jsonl`: one `{"tuple_id", "query", "realism", "kept"}` per line.

The traces go to `evals/traces/synthetic.jsonl`, one trace per line with `id` set to the `tuple_id`, `source` set to `synthetic`, and `tuple_id`.

The tuple script is `${CLAUDE_PLUGIN_ROOT}/skills/generate-synthetic-data/scripts/tuples.py`. Code draws every tuple. The LLM never samples or de-duplicates, because LLM randomness repeats itself.

```text
tuples.py count    DIMENSIONS
tuples.py generate DIMENSIONS --n N [--seed 0] [--exclude FILE] [--prune FILE] --out tuples.jsonl
```

`count` prints the product size. `generate` writes N tuples, or all of them when N is at least the product size. `--exclude` takes a tuples file of ids already used. `--prune` takes `prune.json`. Exit 3 means no tuple is left to draw.

## Steps

| # | Step | Done when |
|---|---|---|
| 1 | Write 3 failure hypotheses with the user. Ask, read their feedback, and read any traces. Propose dimensions that target the hypotheses. Write `dimensions.json`. | The file holds at least 3 dimensions. The user confirmed each hypothesis, or agreed the dimensions in the same turn. |
| 2 | Run `tuples.py count`. Draw 20 tuples with `tuples.py generate --n 20`. Show them to the user. | The user said the 20 are plausible, and they cover each value at least once. Otherwise the user edited the dimensions and you drew again. |
| 3 | Optional prune. Gate G4 first. The LLM writes the ids of unrealistic tuples to `prune.json`. Add every id the user rejects. Draw the 20 again with `--prune prune.json`. | `tuples.jsonl` holds no id the user rejected. |
| 4 | Draw the batch: `tuples.py generate --n 100 --exclude tuples.jsonl --out tuples.batch.jsonl`. Add `--prune prune.json` when the file exists. Append the batch to `tuples.jsonl`, then delete `tuples.batch.jsonl`. | The tuples cover the batch size or the whole product, whichever is smaller. |
| 5 | Turn each tuple into a query with a second prompt (`references/prompts.md`). Score realism from 1 to 5 (gate G4). Set `kept` to true for scores at or above `REALISM_MIN`. | Every line of `queries.jsonl` carries `kept`. It is `null` when realism scoring did not run. |
| 6 | Gate G1. Run the kept queries through the pipeline. Write `evals/traces/synthetic.jsonl`. | The file holds at least 100 traces, or the product is exhausted. |

Notes for the steps:

- **Step 1.** Dimensions are axes of variation that target a failure hypothesis. Start with 3. Add one only when traces show failure along a new axis. A real-estate assistant might use feature (property search, scheduling, email drafting), client persona (first-time buyer, investor, luxury buyer), and scenario type (well-specified, ambiguous, out-of-scope).
- **Step 2.** The user knows which combinations occur in practice. A dimension with more than 20 values cannot be covered by 20 tuples. Split it, or tell the user which values are unseen.
- **Step 5.** Use a separate prompt for the query. One prompt that writes tuple and query together gives repeated phrasing. Mark `kept: false` for a query that is awkward, does not match its tuple, or repeats the wording of another query. `REALISM_MIN` is in `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md`.
- **Step 6.** The pipeline command comes from `evals/config.json` (`pipeline.run`, `pipeline.input_arg`). When the file is missing, ask the user for the command and for the pipeline's side effects. Write the file once, with consent. Capture the full trace: input, every step, tool calls, retrieved documents, and the final output. About 100 traces is a rough target for saturation. Saturation is judged in `error-discovery` step 6, which may ask for another batch.

## Gates

Print the gate in the format below and stop. Fill every line. Continue only when the next user message says yes.

- **G4 `paid-calls`** fires before step 3 and before realism scoring in step 5. Write `Cost: unknown` when no price is known. Never invent a price.
- **G1 `run-pipeline`** fires before step 6. State in `Runs:` the exact pipeline command. State whether tools with side effects (email, booking) are disabled. When they are not, ask the user to run in a sandbox or with those tools off.

```text
GATE G1: run-pipeline
Runs:    <pipeline command with the queries file>
Against: <pipeline path or URL>
Calls:   <N> pipeline runs (estimated; basis: kept queries in queries.jsonl)
Cost:    unknown
Proceed? (yes/no)
```

## Non-interactive runs

In a run with no user (`claude -p`), no answer arrives, so every gate means "no". Build `dimensions.json`, `tuples.jsonl`, and `queries.jsonl` from the input you have. Write each line of `queries.jsonl` with `realism` and `kept` set to `null`, because realism scoring did not run. Leave the pipeline run undone. Print the pipeline command the user must run later, inside the gate G1 block. State which steps did not run and which hypotheses the user did not confirm. Never say a step ran when it did not.

## Hand-off

When `evals/traces/synthetic.jsonl` exists, end with:

`Next: error-discovery. Input: evals/traces/synthetic.jsonl`
