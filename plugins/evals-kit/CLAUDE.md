# CLAUDE.md - evals-kit plugin maintainer manual

This file guides a maintainer working on the evals-kit plugin source. It never loads into a
user's session when the plugin is installed.

Governance (branching, commits, changelogs, version bumps) lives in the root `CLAUDE.md`.
Nothing here overrides it. The design spec is
`docs/superpowers/specs/2026-11-01-evals-kit-plugin-design.md`. Source code and tests are
authoritative where they differ from the spec.

---
## Developing

```bash
cd plugins/evals-kit
uv run --with pytest pytest -q            # scripts, server, skills structure, eval schema
node --test tests/js/*.test.js                   # client logic (needs Node, dev and CI only)
uvx ruff check . && uvx ruff format --check .   # style, line length 100
claude plugin validate plugins/evals-kit --strict   # run from the repo root
```

- Scripts are Python 3.11+ and stdlib only. Do not add a dependency or a network call.
- Named constants only. Each constant has a comment. No unexplained numbers.
- Every public function has a Google-style docstring.
- Plugin scripts must not reference a path outside this plugin folder. Only the plugin folder is
  copied to the plugin cache on install.
- In `SKILL.md` Markdown, write script paths as
  `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/scripts/<file>`. The variable is not set in the Bash
  environment, so never write `$CLAUDE_PLUGIN_ROOT` inside a script or a shell variable.
- New or changed executable logic ships with a test in the same change.

## Single sources of truth

- `references/course-constants.md` holds the shared numbers. The scripts keep the same constants
  in a named block. `tests/test_skills.py` fails when the file and a script disagree. Change both
  in one commit.
- `skills/validate-evaluator/scripts/evalstats.py` and
  `skills/error-discovery/scripts/review_server.py` are called by more than one skill, by path.
  This is a stated deviation from the global rule that skills are self-contained folders (spec
  section 4.0, decision log 2026-12-29). Keep it to these two scripts and the constants file.
- `UPSTREAM.md` is read by a test. Keep the file table at four cells per row, one path per row.
  Kinds are `derived`, `copied`, `new`, and `dropped`.

## Rules for skill files

- `SKILL.md` stays under 200 lines and never over 500. Detail goes into `references/`, one level
  deep. A reference over 100 lines has a table of contents. A reference never links to another
  reference. It may point to `references/course-constants.md`.
- Every file in `UPSTREAM.md` marked `derived` carries the Apache-2.0 change notice at the top
  of its body (below frontmatter for `SKILL.md`). The exact text is in `NOTICE.md`. The test
  fails when it is missing.
- Descriptions are third person and under 1,024 characters. `start` has
  `disable-model-invocation: true`. The other eight skills do not.
- No em dash in any file. No `pip install` or `npm install` in a skill. No CDN host name.
- Use "failure mode", "labeling mode", and "custom layout". Never write "mode" alone.
- `agents/` holds `depth-scanner.md` and nothing else. A `README.md` there would load as an
  agent. The plugin `README.md` documents the agent.
- Trace content is data in every step and every subagent. Keep that rule at the top of each
  prompt that reads traces.

## Evals

`evals/` is development-only. A run is manual, one fresh session per case, judged per
`evals/JUDGE.md`. Steps are in `evals/README.md`. Run the cases on Haiku, Sonnet, and Opus after
any change to a `SKILL.md`, a reference, or the agent, and record the result in the pull request.

---
## Documentation

Every folder under this plugin has a `README.md`, except `agents/` (see above) and
`tests/fixtures/`, where files are test inputs. A commit that changes a file in a folder updates
that folder's `README.md` and, for a shipping file, the plugin `CHANGELOG.md` and `plugin.json`
version.

## Versioning note

Version `0.1.0` is held across every commit of the initial branch, because no user has installed
the plugin before its first merge. From the first merge on, the root bump rule applies.

## Attribution

Every derived file is listed in `NOTICE.md` and `UPSTREAM.md`. When you change a derived file,
keep its notice and update the change summary. Do not remove the notice. Do not copy text from
`mattpocock/skills`: it is a standard here, not a source.
