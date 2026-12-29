# skills/eval-audit/

The `eval-audit` skill. It audits an existing eval pipeline with 14 checks in 6 areas and writes `evals/reports/audit-<date>.md`. Each check gets a status (`Problem exists`, `OK`, or `Cannot determine`) and an evidence citation. Each problem is routed to one skill of this plugin.

## Layout

```text
skills/eval-audit/
├── README.md            this file
├── SKILL.md             steps, rules, report format, hand-off
└── references/
    └── checks.md        the 14 checks: where to look, status rules, fix route
```

## How it works

- The skill opens the real artifacts (traces, judge prompts, labels, reports) before it sets a status. A missing artifact gives `Cannot determine`, never a guess.
- Routes follow the `/evals-kit:start` table. A user with no eval artifacts at all goes to `/evals-kit:start`.
- Label and saturation numbers are named constants in `references/course-constants.md` at the plugin root.

## Attribution

Adapted from the `eval-audit` skill of `ai-evals-course/evals-skills` (Apache-2.0). See `NOTICE.md` and `UPSTREAM.md` at the plugin root.
