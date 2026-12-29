---
name: build-review-interface
description: "Labeling app for LLM traces: per-failure-mode Pass, Fail, or Defer labels, or a custom layout from a field-mapping config. Use when the user needs human labels."
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/build-review-interface/SKILL.md` (Apache-2.0). Modified: rewritten around the bundled review server; adds per-failure-mode labeling mode, config-driven custom layout, confirmation gate, and split step. Modified by Christopher Bischoff. See NOTICE.md.

# Label traces in the review app

This skill collects human Pass, Fail, or Defer labels for one failure mode at a time. It uses the review app that ships with the plugin. The skill writes no HTML or JavaScript. To find failure modes in unlabeled traces, use error-discovery instead.

Read `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md` before step 3. It holds `LABELS_TARGET_PER_CLASS`, `LABELS_MIN_PER_CLASS`, and the split rule. Do not copy those values into other files.

## Terms

- **Failure mode**: one entry in `evals/taxonomy/taxonomy.json`. `<fm>` is its `id`.
- **Labeling mode**: the server option that records one label per trace for one failure mode.
- **Custom layout**: a field-mapping config that decides which record fields the app shows.

## Steps

### 1. Choose the layout

Ask which layout the user needs.

- **Standard layout**: needs `evals/taxonomy/taxonomy.json` with at least one `accepted` failure mode, and a trace file. If the taxonomy holds no `accepted` failure mode, use `error-discovery` step 6 to accept one. If the trace file is missing, use start to route.
- **Custom layout**: for records that are not traces. Write `evals/labels/<fm>.config.json`:

```json
{
  "schema_version": 1,
  "unit": "record",
  "id_field": "id",
  "fields": [
    {"path": "input.query", "label": "Question", "display": "text"},
    {"path": "output.answer", "label": "Answer", "display": "markdown"}
  ],
  "labels": ["Pass", "Fail", "Defer"]
}
```

Config rules:

- `path` is a dotted path into each record. The app only reads it.
- `display` is one of `text`, `markdown`, `code`, `json`.
- `id_field` names the unique id of a record. Labels store it as `trace_id`.
- The config holds no code and no HTML.
- Run `review_server.py inspect` on the records file to list real field names before writing paths.

If `taxonomy.json` lacks the failure mode (common in custom layout), ask the user for its id, name, and definition. Add it with `status: "accepted"`, `evaluator: null`, `examples: []`, and `reviewed_count: 0`.

Done when: one failure mode id and one layout are named. A custom layout has a config file. The server checks the config in step 2 and rejects a path that does not resolve.

### 2. Start the server

Print this gate, fill in the values, and stop. Continue only when the next user message says yes. With the gate, tell the user the label set (Pass, Fail, Defer, one set per failure mode, assigned by the human), that counts come from `review_server.py counts`, that the split comes after labeling, and that the hand-off names `write-judge-prompt` or `write-code-eval` with the split file path.

```text
GATE G2: start the review server
Runs:    python3 ${CLAUDE_PLUGIN_ROOT}/skills/error-discovery/scripts/review_server.py serve --traces evals/traces/<set>.jsonl --dir evals/taxonomy/session --labeling --failure-mode <fm> --labels evals/labels/<fm>.jsonl [--config evals/labels/<fm>.config.json]
Against: 127.0.0.1 on a free port, state in evals/taxonomy/session
Calls:   0 paid calls (estimated; basis: the server has no outbound client)
Cost:    0 (basis: no paid calls)
Proceed? (yes/no)
```

After yes:

1. Run the `Runs:` command in the background. Add `--config` only for a custom layout.
2. Run `python3 ${CLAUDE_PLUGIN_ROOT}/skills/error-discovery/scripts/review_server.py selftest --dir evals/taxonomy/session`.
3. Read the URL from `evals/taxonomy/session/server.json` and give it to the user.

Done when: `selftest` exits 0. Offer the visual check list in `references/ui-rules.md`. The check does not block labeling.

If the run is non-interactive (`claude -p`), no answer arrives, so the gate means no. Write the config, print the exact `serve` command for the user to run later, and stop. State that nothing ran.

If a tool is missing, report it to the user. Never run `pip install` or `npm install`. Never install a browser test tool.

### 3. Plan the sampling

The server records how each trace reached the labeler in the label's `source`: `random`, `cluster`, `suggestion`, or `breadth`. Only `random` and `cluster` traces can enter the test set. Traces picked by an LLM (`suggestion`, `breadth`) fill train and dev only. This keeps the test set free of the agent's own taxonomy bias.

1. Order the review so `random` and `cluster` picks come first. Use `samples.json` from `review_server.py prepare`. When the set is used up, add unlabeled random ids to the list: read `evals/taxonomy/session/samples.json`, append each new id with `"reason": "random"`, and send the full combined list with `review_server.py push --kind samples`. Push replaces the whole list. It does not append and it does not skip duplicates.
2. Reach the test quota per class with `random` and `cluster` picks before adding `suggestion` or `breadth` picks. The quota follows from `LABELS_TARGET_PER_CLASS` and the split rule.
3. Ask the user whether this failure mode needs a code check or a judge. Write the answer to the `evaluator` field (`code` or `judge`) of the failure mode in `taxonomy.json`.

If `random` and `cluster` picks cannot fill the Fail test quota, the split still proceeds with the number available. Warn the user, report the real count, and offer to label more random samples.

Done when: `python3 ${CLAUDE_PLUGIN_ROOT}/skills/error-discovery/scripts/review_server.py counts --labels evals/labels/<fm>.jsonl` prints both class counts and the counts per `source`.

### 4. Label

The human labels each trace and sets the borderline flag on a trace where a reasonable expert could pick either label. The human uses the Defer button for traces they cannot judge. Defer is not counted.

Arm the labeling watch with the Monitor tool, command B:

```text
python3 ${CLAUDE_PLUGIN_ROOT}/skills/error-discovery/scripts/watch_annotations.py --dir evals/taxonomy/session --labels evals/labels/<fm>.jsonl
```

Tell the user how the watch works. Each new or changed label arrives as one `kind: label` event. The Monitor tool stops the watch at its deadline (5 minutes by default). On each deadline notice, start the same command again. After every 10 new `label` events, run `counts` and report both class counts.

Done when: both classes reach `LABELS_TARGET_PER_CLASS`. Or both classes reach `LABELS_MIN_PER_CLASS` and the user chooses to stop early. For an early stop, print a warning that a small test set gives wide error bars, and use `--allow-small` in step 5. An early stop goes to step 5. It never returns to labeling.

### 5. Split

Split now, before any few-shot choice.

```text
python3 ${CLAUDE_PLUGIN_ROOT}/skills/validate-evaluator/scripts/evalstats.py split --labels evals/labels/<fm>.jsonl --out evals/labels/<fm>.split.json [--allow-small]
```

Add `--allow-small` only after an early stop. Exit code 1 means a data error. Read the one-line message, fix the labels, and run again.

Done when: `evals/labels/<fm>.split.json` exists. The counts per set and stratum print. Show the counts to the user and name any warning (for example a short test set).

### 6. Close the session

Stop the watch. Run `python3 ${CLAUDE_PLUGIN_ROOT}/skills/error-discovery/scripts/review_server.py stop --dir evals/taxonomy/session`. Nothing runs after the review ends.

Repeat steps 1 to 6 for each failure mode.

## Hand-off

Print one block:

```text
Next: write-code-eval or write-judge-prompt. Input: evals/labels/<fm>.split.json
```

Choose by the `evaluator` field. `code` goes to write-code-eval. `judge` goes to write-judge-prompt.

## References

- `references/ui-rules.md`: design checklist, keyboard shortcuts, visual check list, optional features.
