# write-code-eval

Builds a code check for one objective failure mode, then records whether it is exact or a proxy.

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Four steps: state the rule, implement, test, record the kind. |

## Behavior

- **Exact check**: writes `evals/judges/<fm>.meta.json` with `exact: true`. No validation follows.
- **Proxy check**: computes TPR and TNR on dev with `evalstats.py metrics`, writes `exact: false`, and hands off to validate-evaluator.
- With no eval framework, the check is one function in `evals/judges/code/<fm>.<ext>`.

Reads `references/course-constants.md` at the plugin root for `TPR_TNR_FLOOR`.

Adapted from ai-evals-course/evals-skills (Apache-2.0). See the plugin `NOTICE.md`.
