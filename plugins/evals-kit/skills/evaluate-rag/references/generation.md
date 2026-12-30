> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/evaluate-rag/SKILL.md` (Apache-2.0). Modified: context relevance defined, faithfulness policy made a user choice, method added for routing each generation failure mode through labeling, judge, and validation. Modified by Christopher Bischoff. See NOTICE.md.

# Generation quality

Evaluate generation after retrieval works. Two dimensions apply: faithfulness and relevance.

## Answer faithfulness

Does the output reflect the retrieved context? Check for:

- **Hallucinations:** information absent from the source documents. Whether a correct fact from the model's own knowledge counts is a user choice (see below).
- **Omissions:** relevant information in the context that the output leaves out.
- **Misinterpretations:** context information that the output represents wrongly.

Use error analysis to find how these appear in this pipeline: what kind of information gets invented, and which constraints get dropped. Each manifestation becomes one failure mode with an `id` in `taxonomy.json`.

### Faithfulness policy

Ask the user once: "Should a correct statement that comes from the model's own knowledge, and not from the retrieved context, count as unfaithful?" Write the answer into the `definition` of the faithfulness failure mode. The judge prompt then states it. Record it as `faithfulness_policy` in `evals/reports/rag-<date>.json`: `strict` (counts as unfaithful) or `parametric_allowed` (does not).

## Answer relevance

Does the output address the user's question? An answer can be faithful to the context and still not answer what the user asked.

## Context relevance

Context relevance is the share of the retrieved chunks in the final context that a human labels relevant to the query. It needs a human label for each (query, chunk) pair. No skill in this plugin builds a chunk-level labeling app, so use it only on a small hand-labeled sample, as a diagnostic during error analysis. Always state this definition. When no such labels exist, leave the column out of the table below and use Recall@k from the retrieval dataset as the retrieval signal.

## Diagnose failures by pattern

"Any" means the value does not change the diagnosis.

| Context relevance | Faithfulness | Answer relevance | Diagnosis |
|---|---|---|---|
| High | High | Low | The generator attended to the wrong section of a correct document. |
| High | Low | Any | Hallucination or misinterpretation of retrieved content. |
| Low | Any | Any | Retrieval problem. Fix chunking, embeddings, or query preprocessing. |

## Build the evaluators

Do not write judges in this skill. For each faithfulness or relevance failure mode, use the three skills in order:

1. build-review-interface (labeling mode): label the failure mode Pass or Fail per trace. The reviewer must see the retrieved context next to the answer. The skill then splits the labels.
2. write-judge-prompt: write one binary judge for that failure mode, with few-shot examples from the training split.
3. validate-evaluator: measure TPR and TNR on dev, then once on test.

Each judge is done when `evals/reports/validate-<fm>.json` exists. Repeat for each failure mode.
