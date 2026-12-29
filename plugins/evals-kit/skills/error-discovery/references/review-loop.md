> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/error-discovery/review-loop.md` (Apache-2.0). Modified: the Monitor watch uses a script with a deadline, depth scans use a read-only agent with validated JSON, suggestions unlock after review, and the taxonomy is human-accepted. Modified by Christopher Bischoff. See NOTICE.md.

# Review loop

Steps 4 to 6 of `error-discovery`. The server runs and the user is reviewing. `RS` and `D` are defined in `SKILL.md`. Say what you are doing at each step. Do not go silent while a scan runs.

## Breadth and depth

Alternate between two kinds of pass.

- **Breadth** covers the file. Pick samples from clusters the user has not seen, plus random picks. The goal is new failure modes.
- **Depth** examines one failure mode. Scan all traces for it. The goal is instances the user missed.

Review broadly until the user finds something, go deep on it, then go broad again.

## Process notes (step 4)

When the watch reports a note:

1. Read `D/annotations.json`.
2. Give each new note a candidate failure mode (open coding). Match an existing failure mode or create one.
3. Merge candidates into failure modes (axial coding). Keep `id` kebab-case. A note you cannot place is "unsorted". Tell the user the count. Do not push it.
4. Write the full working taxonomy to `evals/taxonomy/push-patterns.json` (inside `evals/`, outside `D`), then push it. A patterns push replaces the previous taxonomy:
   `RS push --dir D --kind patterns <file>`

The file shape:

```json
{"failure_modes": [{"id": "ignores-budget", "name": "Ignores stated budget",
  "definition": "...", "examples": [{"trace_id": "...", "quote": "..."}], "count": 3}]}
```

Report new failure modes in one line each. Track which traces and clusters the user has covered. A trace is reviewed when the user presses "Done reviewing" on it.

## Breadth (step 5)

After the user reviews a batch:

1. Find clusters with no reviewed trace in `graph.json`.
2. Pick samples from them. Always add a few random picks. The clusters may miss a dimension that matters.
3. Read `D/samples.json`, add the new samples at the end, and write the full list to `evals/taxonomy/push-samples.json`. Push it with `RS push --dir D --kind samples <file>`. A samples push replaces the whole list, so a partial list drops the earlier samples. Use `reason` `breadth` or `random` for the new ones.
4. Tell the user what you added and why.

```json
{"samples": [{"trace_id": "...", "reason": "breadth", "cluster": 3}]}
```

## Depth (step 5)

Wait for 5 annotated traces of one failure mode before the first scan. Fewer notes are too weak a signal of what the user counts as a failure. Never scan before the user has reviewed anything.

1. Print gate G4 (`SKILL.md`). Ask for the record budget. The budget is the most records one scan reads. When the trace file is larger, pick a seeded random subset of the budget size and include reviewed and unreviewed traces.
2. Start one `evals-kit:depth-scanner` agent per failure mode with the Agent tool. Pass: the failure mode `id`, `name`, `definition`, its example quotes, the path of the trace file, and the list of trace ids to scan. One failure mode gets one agent, not one agent per trace.
3. Run at most 20 agents at once. Claude Code allows 3 levels of nesting. The scanner starts no agent of its own.
4. Each completion arrives as a notification. The agent's final message is a JSON list of suggestions.
5. Validate the list before you use it. Drop an item when any check fails, and tell the user how many you dropped:
   - The list parses as JSON, and each item has every key below.
   - `failure_mode_id` equals the id you gave the agent.
   - `trace_id` is in the list you gave the agent.
   - `quote` appears word for word in the content of that step.
6. Set `state` to `pending` and give each item a unique `id`. Write the list to `evals/taxonomy/push-suggestions.json`. Push it with `RS push --dir D --kind suggestions <file>`.
7. For a suggestion on a trace that is not in `samples.json`, add that trace to the full samples list with `reason` `suggestion` and push the list as in Breadth. Suggestions merge by `id` on push: a new id is added and an existing id is overwritten.

```json
{"suggestions": [{"id": "s-ignores-budget-1", "trace_id": "...", "step": 2,
  "quote": "...", "occurrence": 0, "failure_mode_id": "ignores-budget",
  "reason": "...", "state": "pending"}]}
```

Suggestions are not ground truth. The user accepts or dismisses each one. Prefer recall to precision, because a dismissed false positive costs little and a missed instance costs more. The app shows a suggestion only after the user marks that trace reviewed.

## Re-review

The user's criteria shift as they see more traces. After they find new failure modes, tell them to re-read earlier traces. For example: "You found 3 failure modes since you reviewed traces 0 to 5. A second pass will likely show things you missed."

## Report and converge (step 6)

Report at intervals:

- The failure modes with their counts and how many suggestions are pending.
- Coverage: traces reviewed, clusters covered, clusters left.
- Convergence: whether new traces show known failure modes or new ones.

Stop at saturation (`SKILL.md`). Then ask the user to accept, rename, merge, or dismiss each failure mode. Copy `patterns.json` to `evals/taxonomy/taxonomy.json` with the user's decisions:

```json
{"schema_version": 1,
 "failure_modes": [{"id": "ignores-budget", "name": "...", "definition": "...",
   "status": "accepted", "evaluator": null,
   "examples": [{"trace_id": "...", "quote": "..."}], "reviewed_count": 4}],
 "note": "counts come from diversity sampling, not prevalence"}
```

`status` is `accepted` or `dismissed`, set by the user. Keep `proposed` for a failure mode the user has not decided. `evaluator` stays `null`. The user sets it at labeling time. `reviewed_count` is the number of reviewed traces annotated with that failure mode. Then run `RS stop --dir D`.
