# skills/evaluate-rag/

The `evaluate-rag` skill. It evaluates a retrieval-augmented system in two stages: retrieval (Recall@k, MRR) and generation (faithfulness, relevance). It tunes chunking only when retrieval is the bottleneck. Generation judges go through the labeling, judge, and validation skills of this plugin.

## Layout

```text
skills/evaluate-rag/
├── README.md            this file
├── SKILL.md             steps, gates G3 and G4, faithfulness policy, report file, hand-off
└── references/
    ├── metrics.md       dataset record, synthetic and two-hop recipes, uniqueness check, metric definitions, choosing k
    ├── chunking.md      grid search with gates, stop rule, content-aware chunking
    └── generation.md    faithfulness, relevance, context relevance, diagnosis table, routing to evaluator skills
```

## How it works

- Ground truth is keyed on source spans, not chunk ids. Re-chunking does not invalidate the dataset.
- Synthetic queries pass a uniqueness check (no other chunk holds the answer) and a realism filter (`REALISM_MIN`, in `references/course-constants.md` at the plugin root).
- The chunking grid re-indexes the corpus for each cell, so it needs the user's approval (gate G3) and states its embedding calls (gate G4).
- No script of this plugin computes retrieval metrics. The definitions in `references/metrics.md` are exact, and the user's framework or a short function in the user's project computes them.

## Attribution

Adapted from the `evaluate-rag` skill of `ai-evals-course/evals-skills` (Apache-2.0). See `NOTICE.md` and `UPSTREAM.md` at the plugin root.
