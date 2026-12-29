# references

Plugin-level reference files that more than one skill reads.

| File | Purpose |
|---|---|
| `course-constants.md` | The single source for shared numbers: label targets and minimums, split ratios, realism threshold, TPR and TNR floor, saturation batch size, bootstrap settings. Also holds the CI guidance and the judge-model rule. |

Skills point to it as `${CLAUDE_PLUGIN_ROOT}/references/course-constants.md`. Scripts keep the same constants in a named block. `tests/test_skills.py` fails when a script and this file disagree.

Table rule for `course-constants.md`: column 1 is the constant name in backticks, column 2 is the value as a plain number.
