> Derived from ai-evals-course/evals-skills@80d5f7b, `skills/eval-audit/SKILL.md` (Apache-2.0). Modified: 15 upstream checks merged into 14 with fixed status rules, per-check routes added, similarity and Kappa text corrected. Modified by Christopher Bischoff. See NOTICE.md.

# The 14 checks

Each check has the same fields: where to look, when it is a problem, when it is OK, and the skill that fixes it. A check is `Cannot determine` when the artifact it needs is missing. Cite every status as `path:line` or as the exact query.

## Contents

- Area 1. Error analysis: 1.1, 1.2
- Area 2. Evaluator design: 2.1, 2.2, 2.3, 2.4
- Area 3. Judge validation: 3.1, 3.2, 3.3
- Area 4. Human review: 4.1, 4.2
- Area 5. Labeled data: 5.1
- Area 6. Pipeline hygiene: 6.1, 6.2
- Background reading

## Area 1. Error analysis

### 1.1 Error analysis was done on real or synthetic traces

- **Look in:** labeled trace sets, failure category definitions, notes from trace review.
- **Problem exists when:** evaluators exist and no documented failure categories exist. Error analysis was likely skipped. The evaluators then measure generic qualities ("helpfulness", "coherence") and not actual failures.
- **OK when:** a failure category list exists with example traces for each category.
- **Fix:** error-discovery. When no traces exist, route through `/evals-kit:start`, which names generate-synthetic-data.

### 1.2 Failure categories were observed, not brainstormed

- **Look in:** the failure category names and definitions.
- **Problem exists when:** the names are generic labels from research ("hallucination score", "toxicity", "coherence"). Those suggest brainstorming. Generic categories miss application-specific failures, and evaluators built on them can score well while real problems remain.
- **OK when:** the names describe this application ("missing query constraints", "wrong client tone", "fabricated property features") and each one cites example traces.
- **Fix:** error-discovery, starting from traces.

## Area 2. Evaluator design

### 2.1 Evaluators are binary Pass or Fail

- **Look in:** judge prompts, scoring code, metric definitions.
- **Problem exists when:** an evaluator uses a Likert scale (1 to 5), letter grades, or a numeric score with no stated Pass or Fail threshold. Annotators disagree on the gap between a 3 and a 4, and judges inherit that noise.
- **OK when:** each evaluator returns Pass or Fail against written definitions.
- **Fix:** write-judge-prompt. Convert each scale to a binary criterion with explicit definitions.
- **Scope:** Likert scoring is acceptable for curating a dataset (for example, rating how realistic a synthetic query is). It is not acceptable for measuring failure rates.

### 2.2 Each judge targets one failure mode

- **Look in:** judge prompts.
- **Problem exists when:** a judge evaluates holistically ("Is this response helpful?", "Rate the quality of this output"). Holistic verdicts give no action to take.
- **OK when:** each judge checks one failure mode, with Pass and Fail definitions and few-shot examples.
- **Fix:** write-judge-prompt.

### 2.3 Code checks are used where code can decide

- **Look in:** the list of evaluators and what each one checks.
- **Problem exists when:** an LLM judge decides something code can check: format validation, constraint satisfaction, keyword presence, schema conformance.
- **OK when:** objective criteria use code (regex, parsing, schema validation, execution tests) and judges cover only criteria that need interpretation.
- **Fix:** write-code-eval.

### 2.4 Similarity metrics are not the main evaluator for generation

- **Look in:** metric definitions and dashboards.
- **Problem exists when:** ROUGE, BERTScore, cosine similarity, or embedding distance is the main measure of generation quality. These metrics measure surface overlap. They do not show whether an answer is correct.
- **OK when:** similarity scores are absent, or they serve only as a side signal (for example, ranking retrieval candidates) next to binary evaluators grounded in failure modes.
- **Fix:** write-judge-prompt or write-code-eval, one binary evaluator per failure mode.

## Area 3. Judge validation

### 3.1 Judges are validated against human labels

- **Look in:** confusion matrices, TPR and TNR measurements, alignment scores, `evals/reports/validate-<fm>.json`.
- **Problem exists when:** a judge runs in production and no validation data exists. An unvalidated judge can miss failures or flag passing traces without anyone noticing. This is a critical problem.
- **OK when:** each production judge has a validation record against human labels.
- **Fix:** validate-evaluator.

### 3.2 Alignment is measured with TPR and TNR

- **Look in:** how judge quality is reported.
- **Problem exists when:** the main measure is accuracy, percent agreement, or Cohen's Kappa. With class imbalance, accuracy misleads: a judge that always says Pass scores high when most traces pass, and it catches no failure. Kappa measures agreement between two human annotators. It does not feed the bias-correction formula. TPR and TNR do.
- **OK when:** TPR and TNR are reported per judge.
- **Fix:** validate-evaluator.

### 3.3 Judge examples do not leak from the evaluation data

- **Look in:** the few-shot examples in each judge prompt, and the data used to measure the judge.
- **Problem exists when:** a few-shot example also appears in the data used to measure judge performance. This inflates alignment scores and hides real judge failures. Also a problem when no train, dev, and test split exists.
- **OK when:** few-shot examples come from a training split that the measurement data does not include.
- **Fix:** build-review-interface (step 5, split), then write-judge-prompt (step 3, few-shot from `train`).

## Area 4. Human review

### 4.1 Domain experts review the traces

- **Look in:** who labeled the data and how the reviewers were chosen.
- **Problem exists when:** outsourced annotators with no domain expertise do the labeling. General annotators catch formatting errors and miss domain failures (a wrong medical dosage, an incorrect legal citation, a mismatched property feature).
- **OK when:** a domain expert labels, or two annotators label and resolve every disagreement.
- **Fix:** build-review-interface (labeling mode), with a domain expert as the labeler.

### 4.2 Reviewers see the full trace in a readable form

- **Look in:** the review tool, spreadsheet, or script that shows data to reviewers.
- **Problem exists when:** reviewers see only the final output, so they cannot see where the pipeline broke. Also a problem when the trace appears as raw JSON, unformatted text, or table cells, because reviewers then spend effort parsing instead of judging.
- **OK when:** reviewers see the input, intermediate steps, tool calls, retrieved context, and final output, with markdown rendered, code highlighted, and tables shown as tables.
- **Fix:** build-review-interface.

## Area 5. Labeled data

### 5.1 There is enough labeled data

- **Look in:** label files, counts per class per failure mode.
- **Problem exists when:** a failure mode with an evaluator has fewer labels per class than `LABELS_MIN_PER_CLASS`. Also a problem when error analysis stopped before the last `SATURATION_K` reviewed traces added no new failure mode. Small sets give unreliable failure rates and wide intervals.
- **OK when:** each such failure mode has at least `LABELS_TARGET_PER_CLASS` Pass and that many Fail labels. A count at or above the minimum but below the target is OK. Note that the target is not met and that the intervals will be wide.
- **Fix:** build-review-interface (labeling mode). When too few traces exist, generate-synthetic-data. error-discovery and generate-synthetic-data hold the sampling strategies.

## Area 6. Pipeline hygiene

### 6.1 Error analysis is re-run after significant changes

- **Look in:** dates on the failure category list against dates of model switches, prompt rewrites, new features, and production incidents.
- **Problem exists when:** a significant change came after the last error analysis. Failure modes shift after pipeline changes, and evaluators built for the old pipeline miss the new failures.
- **OK when:** error analysis is newer than the last significant change.
- **Fix:** error-discovery.

### 6.2 Evaluators are maintained

- **Look in:** validation dates, dataset refresh dates, commit history of judge prompts.
- **Problem exists when:** judges were validated once and never again, or the eval datasets do not reflect current usage. Evaluators degrade as the pipeline changes.
- **OK when:** judges were re-validated after each prompt or model change, and datasets were refreshed.
- **Fix:** validate-evaluator (re-validate).

## Background reading

Sources named in the upstream skill:

- Your AI Product Needs Evals, https://hamel.dev/blog/posts/evals/index.html
- LLM Evals FAQ, https://hamel.dev/blog/posts/evals-faq/
- Who Validates the Validators?, https://arxiv.org/abs/2404.12272
- Creating an LLM Judge That Drives Business Results, https://hamel.dev/blog/posts/llm-judge/
- A Field Guide to Improving AI Products, https://hamel.dev/blog/posts/field-guide/
