## Decision: evals-kit skills share one `course-constants.md` and one `evalstats.py`, which breaks the self-contained skill folder rule on purpose.

## Context

The global rule says each skill is a self-contained folder: `SKILL.md` plus its references in one
directory. The evals-kit design (`docs/superpowers/specs/2026-11-01-evals-kit-plugin-design.md`,
section 12, item 11) has several skills that use the same course constants and the same statistics
code. Copies in each skill folder can drift apart. The user accepted the spec defaults on 2026-12-29.

## Alternatives considered

- Copy the constants and the statistics code into every skill folder — rejected. A change to one
  copy leaves the others stale, and a wrong threshold in one skill gives a different result from the
  same data.
- Share `references/course-constants.md` and `evalstats.py` across skills — selected.

## Reasoning

One source of truth for a number or a calculation prevents two skills from disagreeing. The
plugin is one install unit, so the shared files ship with every skill that uses them.

## Trade-offs accepted

- A skill folder no longer works if you copy it out of the plugin alone.
- A change to a shared file can affect every skill that reads it. Tests under `plugins/evals-kit/tests/`
  must cover each consumer.

## Supersedes

none
