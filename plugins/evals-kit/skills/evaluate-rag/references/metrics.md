> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/evaluate-rag/SKILL.md` (Apache-2.0). Modified: span-based ground truth, uniqueness check, per-configuration chunk mapping, k reconciled, two-hop build recipe added, realism threshold set by constant. Modified by Christopher Bischoff. See NOTICE.md.

# Retrieval dataset and metrics

## Contents

- Stages and metrics
- Dataset record
- Building the dataset: manual, synthetic, adversarial, two-hop
- Uniqueness check
- Realism filter
- Mapping spans to chunks
- Metric definitions
- Choosing k
- Metric selection

## Stages and metrics

Score each retrieval stage with the metric that fits its job.

- **First-pass retrieval:** Recall@k. Include every relevant chunk, even with noise. A model can ignore irrelevant text. It cannot answer from text it never received.
- **Reranking and final context:** Precision@k, MRR, or NDCG@k. Put the most relevant chunks first.

## Dataset record

`evals/traces/rag/queries.jsonl`, one query per line:

```json
{"query_id": "q-1", "query": "...", "type": "factual", "answers": [{"source_doc": "docs/a.md", "answer_span": "exact text"}], "realism": 4}
```

- `type` is `factual` or `multi-hop`. A multi-hop query has two or more `answers`, and the system needs all of them.
- `answer_span` is text copied verbatim from `source_doc`.
- The record holds no chunk id. Chunk ids change whenever the chunking configuration changes, so a label keyed on a chunk id becomes wrong after re-chunking. Spans stay valid.

## Building the dataset

**Manual curation (highest quality).** Write realistic questions. For each one, copy the exact answer span from the source document.

**Synthetic generation (scalable).** For each chunk, ask an LLM to extract one self-contained fact, copy the exact span, and write a question that only that fact answers. Use gate G4 first. The call count is the number of chunks times the queries per chunk.

```text
Given a chunk of text, extract one specific, self-contained fact from it.
Copy the exact words of the fact from the chunk.
Then write a question that is directly and unambiguously answered
by that fact alone.

Return JSON: { "fact": "...", "answer_span": "<exact words>", "question": "..." }

Chunk: "{text_chunk}"
```

**Adversarial questions (harder).** Write queries that resemble content in several chunks and are answered by one.

1. Select target chunk A that holds a clear fact.
2. Find similar chunks B and C by embedding search. They share terms with A and lack the answer.
3. Prompt the LLM to write a question that uses the terms of B and C and is answered only by A.

Illustration, not data. Chunk A: "In April 2020, the company reported a 17% drop in quarterly revenue, its largest decline since 2008." Chunk B: "The company experienced significant losses in 2008 during the financial crisis." Question: "When did the company experience its largest revenue decline since the 2008 financial crisis?" Only chunk A answers it. Chunk B is a distractor.

**Two-hop queries.** Use these steps:

1. Pick a pair of documents joined by a linking fact (for example, a document that names a product and a second document that gives that product's limits).
2. Write one question that needs both documents.
3. Copy one answer span from each document into `answers`. Set `type` to `multi-hop`.

## Uniqueness check

A synthetic query is valid only when no other chunk holds the answer. If another chunk holds the same fact, a correct retrieval of that chunk counts as a miss, and the dataset undercounts recall.

1. Normalize whitespace and case. Search every chunk of the corpus for the `answer_span`. Any hit outside the source chunk fails the check.
2. For a paraphrase of the same fact, retrieve the nearest chunks to the question by embedding search and ask an LLM whether each one states the same fact. Gate G4 covers these calls.
3. On a failure, drop the query or reword it with details that only one chunk holds.

## Realism filter

Rate each synthetic query for realism from 1 to 5 with a few-shot LLM prompt. Keep queries at or above `REALISM_MIN`. Likert scoring is acceptable here, because the goal is fuzzy ranking for dataset curation and not a failure rate. Store the score in `realism`. The uniqueness check, and not a stricter threshold, handles the duplicate-fact risk.

## Mapping spans to chunks

For each chunking configuration, build the chunk list, then mark a chunk as covering an answer when its text comes from `source_doc` and contains the `answer_span`. A span cut by a chunk boundary is covered by neither chunk. That loss is the chunking effect the chunking grid measures, so keep it in the numbers.

## Metric definitions

Let `top_k` be the first k retrieved chunks for a query. An answer is covered when at least one chunk in `top_k` covers it.

```text
Recall@k    = (answers covered by top_k) / (number of answers for the query)
Precision@k = (chunks in top_k that cover at least one answer) / k
MRR         = (1/N) * sum over queries of 1 / rank of the first chunk that covers an answer
              (a query with no such chunk adds 0)
```

The denominator of Recall@k is the number of answers in the record, so duplicate chunks and overlapping chunks cannot change it.

**NDCG@k** applies when chunks have graded relevance from a human label:

```text
DCG@k  = sum for i = 1..k of rel_i / log2(i + 1)
IDCG@k = DCG@k with the chunks sorted by decreasing relevance
NDCG@k = DCG@k / IDCG@k
```

Caveat: a perfect ranking of weakly relevant chunks can outscore a highly relevant chunk ranked lower. Report Recall@k next to NDCG@k.

**Two-hop Recall@k** is the share of multi-hop queries where every answer is covered by `top_k`. Classify each miss as a hop 1 miss, a hop 2 miss, or a rank miss (both chunks exist in the results but one sits below k).

Compute these in the user's retrieval framework, or in a short function in the user's project. No script of this plugin computes them. Report each metric per query type.

## Choosing k

- **First-pass stage:** k is the user's retrieval cutoff, the number of chunks this stage hands to the next stage.
- **Final context** (the chunks sent to the generator): k depends on the query type. A factual lookup uses 1 to 2. A synthesis query such as "summarize market trends" uses 5 to 10.

Recall@k at the first-pass cutoff answers "did retrieval find it". Precision@k, MRR, and NDCG@k at the final-context k answer "did ranking put it first".

## Metric selection

| Query type | Primary metric |
|---|---|
| Single-fact lookup | MRR |
| Broad coverage needed | Recall@k |
| Ranked quality matters | NDCG@k or Precision@k |
| Multi-hop reasoning | Two-hop Recall@k |
