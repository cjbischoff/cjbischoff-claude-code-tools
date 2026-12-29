---
name: evaluate-rag
description: "RAG evaluation: retrieval (Recall@k, MRR) and generation (faithfulness, relevance) scored separately, chunking tuned when retrieval is the bottleneck. Use when the system retrieves documents before it answers."
---

> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/evaluate-rag/SKILL.md` (Apache-2.0). Modified: ground truth keyed on answer spans, uniqueness check added, k reconciled, context relevance defined, generation routed through the labeling and validation skills, chunking grid gated and bounded, upstream grid numbers removed. Modified by Christopher Bischoff. See NOTICE.md.

# Evaluate RAG

Score the retrieval stage and the generation stage of a retrieval-augmented system separately. Fix retrieval first, because a model cannot answer from content it never received.

Shared numbers (`REALISM_MIN`) are in `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md`. Read that file before step 2.

## Steps

| # | Step | Done when |
|---|---|---|
| 1 | Run error analysis on end-to-end traces with error-discovery. Compare what was retrieved with what the model needed. Decide which stage fails: retrieval, generation, or both. The traces must show the retrieved chunks (for example as `tool_result` steps). | `evals/taxonomy/taxonomy.json` names retrieval or generation failure modes. |
| 2 | Build the retrieval dataset. Key ground truth on source spans or answer strings, never on chunk ids. Map spans to chunk ids for each chunking configuration. Run the uniqueness check on every synthetic query. Score realism and keep queries at or above `REALISM_MIN`. Method and prompts: `${CLAUDE_PLUGIN_ROOT}/skills/evaluate-rag/references/metrics.md`. Synthetic generation and realism scoring need gate G4 first. | `evals/traces/rag/queries.jsonl` holds at least 50 queries, or the number the user chose. The 50 is a chosen value, because the upstream skill gives none. |
| 3 | Measure Recall@k per query type. At this stage k is the user's first-pass retrieval cutoff. The small k for factual lookups applies to the final context only (see `metrics.md`). Add a two-hop set when the system answers multi-hop questions. | Recall@k is printed for `factual` and for `multi-hop` queries, and written to `evals/reports/rag-<date>.json`. |
| 4 | Evaluate generation. Each faithfulness or relevance failure mode goes through build-review-interface (labeling mode, split), then write-judge-prompt, then validate-evaluator. Ask the faithfulness policy question once and record the answer. Definitions: `${CLAUDE_PLUGIN_ROOT}/skills/evaluate-rag/references/generation.md`. | Each generation judge has `evals/reports/validate-<fm>.json`. |
| 5 | Run this step only when step 3 shows retrieval as the bottleneck. Grid-search the chunking configuration with `${CLAUDE_PLUGIN_ROOT}/skills/evaluate-rag/references/chunking.md`. Gate G3 (re-index) and gate G4 (embedding calls) come first. The user approves the number of grid cells at the gate. | The grid result is in `evals/reports/rag-<date>.json`. Every number is measured on the user's corpus. |

Steps 3 and 5 run on the dataset from step 2. Start step 4 after step 3 shows that retrieval works.

## Gates

Print each gate in the exact text format, then stop until the next user message says yes:

```text
GATE <id>: <action in one phrase>
Runs:    <exact command or call, one line>
Against: <path, URL, model id, or index name>
Calls:   <N> <kind> (estimated; basis: <how N was computed>)
Cost:    <unknown | estimate with its basis>
Proceed? (yes/no)
```

- **G3 `reindex`:** the chunking grid re-indexes the corpus once per grid cell.
- **G4 `paid-calls`:** synthetic QA, realism scoring, the uniqueness check, embedding calls for each grid cell, and every judge run.

Use `Cost: unknown` when no price is known. Never invent a price. In a non-interactive run (`claude -p`) a gate means "no": build the files, print the command to run later, and never claim a step ran when it did not.

## Faithfulness policy

A fact that is correct but absent from the retrieved context can count as a hallucination or not. This is the user's choice. Ask once: "Should a correct statement that comes from the model's own knowledge, and not from the retrieved context, count as unfaithful?" Record the answer in the `definition` of the faithfulness failure mode in `taxonomy.json` and as `faithfulness_policy` in the report (`strict` or `parametric_allowed`).

## Report file

`evals/reports/rag-<date>.json`. Get the date from `date +%F`. Fields:

```json
{"date": "<date>", "k": 0, "queries": {"n": 0, "factual": 0, "multi_hop": 0},
 "chunking": {"unit": "tokens", "size": 0, "overlap": 0},
 "recall_at_k": {"factual": 0.0, "multi-hop": 0.0},
 "grid": [{"size": 0, "overlap": 0, "recall_at_k": 0.0, "n_queries": 0}],
 "stop_reason": "full_grid | no_gain",
 "faithfulness_policy": "strict | parametric_allowed"}
```

Omit `grid` and `stop_reason` when step 5 does not run. The zeros are placeholders, not results.

## Rules

- Measure retrieval and generation separately. A single end-to-end correctness number hides which stage failed.
- Read traces before choosing metrics.
- Validate retrieval results against real user queries now and then. A dataset built from synthetic queries can fit the synthetic data and miss real behavior.
- Binary evaluators grounded in failure modes score generation. Similarity metrics (ROUGE, BERTScore, cosine similarity) are not the main generation evaluator.
- Check context grounding whenever you evaluate generation.
- Skills never run `pip install` or `npm install`. Report a missing tool to the user.

## Hand-off

- Generation work: `Next: build-review-interface (labeling mode), once per generation failure mode. Input: evals/taxonomy/taxonomy.json.`
- Retrieval-only work: `Next: none. Result: evals/reports/rag-<date>.json.`
