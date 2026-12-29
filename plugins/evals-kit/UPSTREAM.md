# Upstream map

This file maps every file of the upstream repository to the file in this plugin that replaces it.
Upstream is `ai-evals-course/evals-skills` (<https://github.com/ai-evals-course/evals-skills>),
Apache-2.0, pinned at commit `80d5f7b` (full hash `80d5f7b0127c7572ed9e9339937adbfd7240ffeb`).
See [`NOTICE.md`](NOTICE.md) for attribution and license terms.

## Kinds

| Kind | Meaning |
|---|---|
| `derived` | The file is rewritten from upstream text or method. It carries the Apache-2.0 section 4(b) change notice. |
| `copied` | The file is a byte copy of the upstream file. |
| `new` | The file holds no upstream text. It has no notice. |
| `dropped` | Upstream has the file. This plugin does not. |

## Files

Each row has four cells: the upstream path (`-` when none), the plugin path (`-` when none), the
kind, and a one-line change summary. A test reads this table. Keep one path per row.

| Upstream path | Plugin path | Kind | Change |
|---|---|---|---|
| `LICENSE` | `LICENSE` | copied | Byte copy. The unfilled copyright line stays unfilled. |
| `skills/evals-start/SKILL.md` | `skills/start/SKILL.md` | derived | Rewritten as a user-invoked router with artifact-based rows and a labeling route. |
| `skills/generate-synthetic-data/SKILL.md` | `skills/generate-synthetic-data/SKILL.md` | derived | Code draws the tuples. A gate guards the pipeline run. File formats and a hand-off are added. |
| `skills/generate-synthetic-data/SKILL.md` | `skills/generate-synthetic-data/references/prompts.md` | derived | Query and prune prompts, with the realism score on one shared threshold. |
| `skills/error-discovery/SKILL.md` | `skills/error-discovery/SKILL.md` | derived | Steps rewritten around a bundled review server, a gate, and a human-accepted taxonomy. |
| `skills/error-discovery/SKILL.md` | `skills/error-discovery/references/ui-spec.md` | derived | The encoding and view specification merged once, with dataset-specific examples removed. |
| `skills/error-discovery/review-loop.md` | `skills/error-discovery/references/review-loop.md` | derived | Sequence split kept. Watch mechanism, subagent bounds, and anchoring rules corrected. |
| `skills/build-review-interface/SKILL.md` | `skills/build-review-interface/SKILL.md` | derived | Rewritten around the bundled server. Adds per-failure-mode labeling and config-driven custom layout. |
| `skills/build-review-interface/SKILL.md` | `skills/build-review-interface/references/ui-rules.md` | derived | Design guidance merged into one checklist. Playwright testing replaced by a check list. |
| `skills/write-code-eval/SKILL.md` | `skills/write-code-eval/SKILL.md` | derived | Adds exact versus proxy checks, a validation path for proxies, and a no-framework default. |
| `skills/write-judge-prompt/SKILL.md` | `skills/write-judge-prompt/SKILL.md` | derived | Order fixed: split before few-shot. Output format, model rule, and artifact added. |
| `skills/write-judge-prompt/SKILL.md` | `skills/write-judge-prompt/references/four-components.md` | derived | The four prompt components, without the long example in the prerequisite. |
| `skills/validate-evaluator/SKILL.md` | `skills/validate-evaluator/SKILL.md` | derived | Split moved to label time. Statistics moved to a script. Exit and fresh-test rules added. |
| `skills/validate-evaluator/SKILL.md` | `skills/validate-evaluator/references/remedies.md` | derived | Remedies in a fixed order, with a judge-model rule and code-check remedies. |
| `skills/validate-evaluator/SKILL.md` | `skills/validate-evaluator/references/aggregate-rate.md` | derived | Upstream steps 7 and 8 merged. Bootstrap corrected. Confidence guidance rewritten. |
| `skills/eval-audit/SKILL.md` | `skills/eval-audit/SKILL.md` | derived | The no-infrastructure branch removed. Every check gets a status and a citation. |
| `skills/eval-audit/SKILL.md` | `skills/eval-audit/references/checks.md` | derived | The 14 checks in 6 areas, with the Kappa rationale corrected. |
| `skills/evaluate-rag/SKILL.md` | `skills/evaluate-rag/SKILL.md` | derived | Ground truth keyed on spans. Gates for re-index. Generation routed to the judge workflow. |
| `skills/evaluate-rag/SKILL.md` | `skills/evaluate-rag/references/metrics.md` | derived | Recall@k, MRR, and a two-hop recipe, with the uniqueness check. |
| `skills/evaluate-rag/SKILL.md` | `skills/evaluate-rag/references/chunking.md` | derived | Grid search with measured numbers and a stop rule. Upstream example numbers removed. |
| `skills/evaluate-rag/SKILL.md` | `skills/evaluate-rag/references/generation.md` | derived | Faithfulness and relevance methods, with context relevance defined. |
| `.claude-plugin/plugin.json` | `.claude-plugin/plugin.json` | new | Own manifest with no upstream text. JSON cannot carry a notice. Credit is in NOTICE.md and README.md. |
| `.claude-plugin/marketplace.json` | `-` | dropped | The repo marketplace manifest lists this plugin instead. |
| `.codex-plugin/plugin.json` | `-` | dropped | Claude Code only. |
| `.agents/plugins/marketplace.json` | `-` | dropped | Claude Code only. |
| `README.md` | `-` | dropped | Replaced by the plugin README. |
| `workflow.png` | `-` | dropped | The workflow is a Mermaid diagram in the plugin README. |
| `skills/evals-start/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/generate-synthetic-data/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/error-discovery/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/build-review-interface/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/write-code-eval/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/write-judge-prompt/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/validate-evaluator/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/eval-audit/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `skills/evaluate-rag/agents/openai.yaml` | `-` | dropped | Claude Code only. |
| `-` | `README.md` | new | Plugin overview, credit, and agent documentation. |
| `-` | `CHANGELOG.md` | new | Release notes. |
| `-` | `CLAUDE.md` | new | Maintainer manual. |
| `-` | `NOTICE.md` | new | Attribution and Apache-2.0 notices. |
| `-` | `UPSTREAM.md` | new | This file. |
| `-` | `ruff.toml` | new | Line length 100. |
| `-` | `agents/depth-scanner.md` | new | Subagent for the depth scan. Read-only tools. |
| `-` | `references/course-constants.md` | new | One source for the numbers that several skills use. |
| `-` | `references/README.md` | new | Folder guide. |
| `-` | `skills/start/README.md` | new | Folder guide. |
| `-` | `skills/generate-synthetic-data/README.md` | new | Folder guide. |
| `-` | `skills/error-discovery/README.md` | new | Folder guide. |
| `-` | `skills/build-review-interface/README.md` | new | Folder guide. |
| `-` | `skills/write-code-eval/README.md` | new | Folder guide. |
| `-` | `skills/write-judge-prompt/README.md` | new | Folder guide. |
| `-` | `skills/validate-evaluator/README.md` | new | Folder guide. |
| `-` | `skills/eval-audit/README.md` | new | Folder guide. |
| `-` | `skills/evaluate-rag/README.md` | new | Folder guide. |
| `-` | `skills/validate-evaluator/scripts/evalstats.py` | new | Split, check, metrics, correct, and confidence interval. |
| `-` | `skills/generate-synthetic-data/scripts/tuples.py` | new | Tuple count and seeded draw without materializing the product. |
| `-` | `skills/error-discovery/scripts/review_server.py` | new | Local review and labeling server. |
| `-` | `skills/error-discovery/scripts/render.py` | new | Markdown subset to a sanitized block tree. |
| `-` | `skills/error-discovery/scripts/cluster.py` | new | TF-IDF, k-means, and power-iteration PCA. |
| `-` | `skills/error-discovery/scripts/watch_annotations.py` | new | Annotation and label watch for the Monitor tool. |
| `-` | `skills/error-discovery/scripts/assets/app.js` | new | Review app client logic. |
| `-` | `skills/error-discovery/scripts/assets/app.css` | new | Review app styles. |
| `-` | `skills/error-discovery/scripts/assets/index.html` | new | Review app page. |
| `-` | `tests/README.md` | new | Test guide. |
| `-` | `tests/test_skills.py` | new | Structure, notice, constant, and hygiene checks. |
| `-` | `tests/test_evals.py` | new | Eval case schema checks. |
| `-` | `tests/test_evalstats.py` | new | Statistics script tests. |
| `-` | `tests/test_review_server.py` | new | Review server tests. |
| `-` | `tests/test_watch.py` | new | Watch script tests. |
| `-` | `tests/test_render.py` | new | Renderer tests. |
| `-` | `tests/test_cluster.py` | new | Clustering tests. |
| `-` | `tests/test_tuples.py` | new | Tuple script tests. |
| `-` | `tests/js/app.test.js` | new | Client logic tests for the Node built-in runner. |
| `-` | `evals/README.md` | new | Eval guide. |
| `-` | `evals/cases.json` | new | Behavioral cases. |
| `-` | `evals/JUDGE.md` | new | Judging protocol. |

## Intentional deviations

The plugin changes upstream on purpose. Each item below names the upstream line (`<key>:<line>`
against upstream `SKILL.md` at `80d5f7b`) and the change. The design spec holds the full
reasoning: `docs/superpowers/specs/2026-11-01-evals-kit-plugin-design.md`, section 4.

Citation keys: `es` evals-start, `ed` error-discovery, `rl` error-discovery/review-loop.md, `ea`
eval-audit, `er` evaluate-rag, `gs` generate-synthetic-data, `bri` build-review-interface, `wce`
write-code-eval, `wjp` write-judge-prompt, `ve` validate-evaluator. `ADV` is the adversarial
review of upstream. `WFA` is the writing-for-agents standard.

### Whole plugin

- Claude Code only. No Codex or other platform files (decision D6).
- Nine skills are rewritten to the writing-for-agents standard (WFA) and Anthropic skill
  guidance. Each modified file carries the visible change notice that Apache-2.0 section 4(b)
  requires.
- A new step that upstream lacks: per-failure-mode Pass, Fail, or Defer labeling in
  `build-review-interface`, and a `start` route for "has taxonomy, needs labels" (ADV:12, D4).
- Executable logic moves out of prose into tested stdlib scripts under `skills/<name>/scripts/`
  (ADV:17, D3).
- Numbers that several skills share live in `references/course-constants.md`. Upstream repeated
  them with conflicts (labels 20 versus 50, realism 3 versus 4, judge model advice).
- Every side effect passes a confirmation gate (D9). Upstream ran the pipeline, a server, and
  paid calls without a stated stop.

### start

- Negation in a pointer (`es:6-7`), duplicated sibling pointers and no-op lines (`es:17-25`), and
  a catch-all branch are removed.
- Missing route for labels added (ADV:12).
- `es:21` and `ea:156-162` disagreed on the no-traces route. `eval-audit` now routes through the
  `start` rows only.
- The skill is user-invoked (`disable-model-invocation: true`, D5). Upstream paid permanent
  description load to restate sibling pointers.

### generate-synthetic-data

- Unconfirmed live pipeline run with email and booking tools (`gs:107-109`, `gs:41`) now sits
  behind gate G1.
- LLM randomness and de-duplication (`gs:65`) replaced by `tuples.py`.
- Non-interactive path added (`gs:54`).
- Realism threshold conflict with `er:68` resolved to one shared constant.
- Contradiction `gs:121` versus `gs:7-8` removed. Stratified sampling of real data moved to
  `error-discovery`.
- Missing hand-off and file formats added. Anti-patterns `gs:125-131` removed or paired with a
  positive instruction. No-op line `gs:14` removed.

### error-discovery

- Bind host (`ed:119`, ADV:13): the server binds `127.0.0.1` only and has no host flag.
- XSS through marked.js (`ed:160`, ADV:14): trace text renders as a sanitized block tree.
- Prompt injection into depth subagents (`rl:43`, ADV:15): trace content is data in every step.
- No hand-off (ADV:16) and executable logic regenerated on each run (ADV:17) fixed.
- Sample size for N at or below 50 (ADV:19, `ed:193`): every trace is reviewed.
- CDN scripts (`ed:160,164`) and the false "no dependencies" claim removed.
- Unbounded subagent cost (`rl:41-43`) bounded by a sample budget at a gate.
- Unspecified features (`ed:191`), anchoring (`rl:45,49`), and unbounded "study thoroughly"
  (`ed:24`) fixed.
- Undocumented `persistent: true` monitor option (`rl:25`) replaced by a documented Monitor watch.
- Duplicated progress text (`ed:18-20`, `rl:15-17`) and the key-principles recap (`rl:75-83`)
  removed.
- The taxonomy is human-accepted (`rl:34,77` let the agent own it). The up-front brainstorm
  (`ed:65-67`) is dropped.
- Contradiction `ed:10` versus `ed:203` resolved: one skill with an interactive and a
  non-interactive branch.

### build-review-interface

- Missing labeling workflow (ADV:12) added.
- Trigger collision with `error-discovery` (`bri:5-6`) fixed by the leading word "label".
- Description in second person (`bri:3-6`, ADV:20) rewritten in third person.
- No backend named (`bri:13`) fixed. No custom-layout mechanism: a config replaces agent-written
  code.
- Cmd+S and the focus guard (`bri:48-53,73`) fixed. Labels save on every change.
- Playwright install without asking (`bri:79`) replaced by `selftest`, node tests, and a manual
  check.
- Scheme-unrestricted links (`bri:75`) restricted to http and https.
- Fuzzy visual review (`bri:81-85`) replaced by a check list. Overview omitting Defer (`bri:13`
  versus `bri:34`), counter wording (`bri:42`), and checklist duplication (`bri:69-75`) fixed.

### write-code-eval

- Vague bar in step 3 (`wce:15`) replaced by a done-when line.
- Code proxies had no validation path (`ve:6-7`, `wce:15`, ADV:6). Proxy checks now get TPR and
  TNR against the floor. Exact checks skip validation.
- Routing repeats (`wce:13`, `wce:27`) removed. The keyword-proxy example moved here from
  `wjp:19`.

### write-judge-prompt

- Circular order and few-shot before split (`wjp:99-100`, ADV:7): the split is made at label
  time, then few-shot comes from `train` only.
- Borderline cases from train (`wjp:98` versus `ve:38`) reconciled.
- Label count (`wjp:18`) replaced by the shared constants.
- Missing completion and artifact added. Long example in a prerequisite (`wjp:19`) moved.
- Anti-patterns `wjp:136-144` deduplicated. The unsourced plateau claim (`wjp:101`) dropped.
  Vendor text (`wjp:105`) made neutral.
- Model choice (`wjp:134`, `ve:114`, ADV:18) resolved to one rule: most capable available model,
  a different family from the task model, exact id recorded.

### validate-evaluator

- Self-contradiction (`ve:124`, ADV:7): a burned test set needs a fresh test set.
- No exit below 80 percent (`ve:32-198`) fixed with the `uncalibrated` verdict.
- Step 7 "Optional" while step 8 and `ve:214` depend on it, and an overview that lists 5 steps
  against 8 in the body (`ve:16-20`): fixed.
- Python embedded in `SKILL.md` (`ve:44-56,76-83,151-181`, ADV:17) moved to `evalstats.py`.
- TPR-versus-TNR lever claim (`ve:206`, ADV:8) corrected: the better lever depends on the
  production pass rate.
- Bootstrap flaws (production pass rate held fixed, ADV:7) fixed.
- Unverified `judgy` API (`ve:183-198`) dropped. The script replaces it.
- Kappa reason: `ea:96-98` was wrong and `ve:85` was right.
- Unsourced "below 60 labels CIs widen" (`ve:204`) replaced by computed intervals.
- Proxy code checks now qualify for validation (`ve:6-7` excluded them).

### eval-audit

- `ea:170` versus `ea:175` conflict removed. "etc." and "vanity metrics" in the description
  (`ea:5`) removed.
- Branch overlap with `start` (`ea:6-7`): the no-infrastructure branch is removed.
- Anti-patterns `ea:177-183` repeated other text, so they became completion criteria.
- Duplicates `ea:24/28` and `ea:34/166` merged.
- Wrong Kappa rationale (`ea:96-98`) corrected.
- Label framing (`ea:132` versus `ve:25`) and retrieval overstatement (`ea:80`) fixed.

### evaluate-rag

- Label invalidation under re-chunking (`er:35,121`): ground truth keys on source spans.
- Undefined "context relevance" (`er:153`) defined or removed.
- Duplicate-fact false negatives (`er:39-52`, denominator `er:75`) handled by a uniqueness check.
- Realism conflict with `gs:105` and unreconciled k (`er:106` versus `er:30`) resolved.
- Invented grid numbers (`er:125-132`) replaced by measured values.
- Missing generation method (`er:147-149,176`) added. No cost warning (`er:121`, `er:39`) fixed
  with gates G3 and G4.
- No skill pointers and the overview versus prerequisites duplicate (`er:14`, `er:22`) fixed. The
  description overlap with `generate-synthetic-data` removed.
