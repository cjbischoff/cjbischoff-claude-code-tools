> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/evaluate-rag/SKILL.md` (Apache-2.0). Modified: gates and cost basis added, stopping rule added, upstream example numbers removed. Modified by Christopher Bischoff. See NOTICE.md.

# Chunking grid search

Chunking is a tunable setting. The same retriever returns different metrics when only the chunking changes. Run this grid only when Recall@k shows retrieval as the bottleneck (evaluate-rag step 3).

## Before the grid

1. Fix the retrieval dataset (`evals/traces/rag/queries.jsonl`). Ground truth is keyed on answer spans, so the same dataset works for every configuration.
2. Choose the grid with the user: chunk sizes and overlaps. Count the cells. Do not copy sizes or scores from another corpus. The table in a published guide is an illustration, and its scores do not transfer.
3. Estimate the work per cell. Re-indexing embeds every chunk of the corpus. The queries are embedded too.
4. Print gate G3 and gate G4. The user approves the number of cells at the gate.

Example of gate G3 (values in angle brackets come from the user's setup):

```text
GATE G3: re-index the corpus for each chunking grid cell
Runs:    <re-index command>, once per cell
Against: <index name>
Calls:   <cells> re-indexes (estimated; basis: <sizes> x <overlaps> from the approved grid)
Cost:    unknown
Proceed? (yes/no)
```

Gate G4 states the embedding calls: `<cells> x (<chunks per cell> + <queries>)`, with the basis. Use `Cost: unknown` when no price is known.

## Run

For each cell, in order:

1. Re-index the corpus with that size and overlap.
2. Map the answer spans to chunks for that configuration. A chunk covers an answer when it comes from the answer's `source_doc` and contains the `answer_span`. A span cut by a chunk boundary counts as a miss. That loss is the chunking effect this grid measures.
3. Measure Recall@k at the first-pass cutoff on every query. Also record NDCG@k or MRR when ranking matters.
4. Append `{"size", "overlap", "recall_at_k", "n_queries"}` to `grid` in `evals/reports/rag-<date>.json`.

## Stop rule

Stop after the full grid, or earlier when two consecutive cells each fail to beat the best Recall@k so far by more than the Wilson 95% half-width for the query count.

For a Recall@k of `p` over `n` queries, with z = 1.96:

```text
half_width = z * sqrt(p(1-p)/n + z^2/(4n^2)) / (1 + z^2/n)
```

This treats Recall@k as a share of n queries. It is a close approximation when most queries have one answer. A gain smaller than the half-width does not separate two cells from noise. Set `stop_reason` to `full_grid` or `no_gain`.

## Report

Show the grid as a table of the measured values and name the best cell. Say how many queries produced each number. When the best cell beats the second best by less than the half-width, say the two are not separated.

## Content-aware chunking

When fixed-size chunks split related information, try these changes as extra cells:

- Cut at natural document boundaries (sections, paragraphs, steps).
- Prepend the document title and section headings to each chunk before embedding.

Each change is a new configuration. It needs its own re-index, so it needs its own gate.
