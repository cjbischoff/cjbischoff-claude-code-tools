---
type: architecture-overview
title: readme-keeper Plugin Overview
description: The readme-keeper plugin — its four modes (create, update, check, review), the marker-based regeneration contract, the stdlib drift checker, and the offline CI template it installs into a target repository.
tags: [readme-keeper, documentation, readme, drift-check, markers]
resource: /plugins/readme-keeper
---

# readme-keeper overview

`readme-keeper` writes a README from a repository's own code and keeps it true as the code
changes. Its premise: a README's failure mode is plausible text that does not match the code —
an install command that fails, a script that does not exist, a license nobody chose. Every fact
it writes traces to a file in the repo, and a stdlib checker verifies the claims a machine can
verify. It never executes target-repo code and never edits hand-written text outside its own
markers.

## Four modes

| Mode | Command | Writes? | What it does |
|---|---|---|---|
| `create` | `/readme-keeper:create` | after approval | Inspects the repo, reports each fact with its `file:line` source and confidence, asks what the code cannot answer, drafts only the sections the project earns, checks the draft, shows a diff |
| `update` | `/readme-keeper:update` | after approval | Regenerates only the content between `readme-keeper` markers; text outside markers is never edited |
| `check` | `/readme-keeper:check --all` | never | Offline drift report: commands, paths, anchors, license, badges, markers (`--links`/`--prose` are opt-in) |
| `review` | `/readme-keeper:review --score` | never | Reader-rubric critique with P0/P1/P2 findings; `--score` adds a report-only 0-100 score, never iterated on |

An explicit mode word or slash command wins; otherwise the skill infers the mode ("improve the
README" on an existing file goes to `review` first, offering `update` for generated-region
findings). A README with no markers still goes through `update`, which proposes markers first
without changing any text.

```mermaid
flowchart LR
    R[Repo files] --> F[Fact report: claim, file:line, confidence]
    F --> D[Draft or regenerate marked regions]
    D --> C[check.py: commands, paths, anchors, license, badges, markers]
    C -->|P0 found| D
    C --> P[Diff + needs-manual-fill list]
    P --> Q{Write?}
    Q -->|yes| W[Write README]
    Q -->|no| S[Stop]
```
*The create/update loop, grounded in `skills/readme-keeper/SKILL.md` and `README.md`.*

## `create`: type classification and depth

`create` refuses if the target README already exists (it suggests `update` instead). It
classifies the repo's type (first match wins) and loads the matching reference under
`skills/readme-keeper/references/types/`:

| Type | Signal | Reference |
|---|---|---|
| Claude Code plugin or marketplace | `.claude-plugin/plugin.json` or `marketplace.json` | `types/plugin.md` |
| AI/ML project | LLM/embedding dependency, vector store, `eval(s)/`, prompt files | `types/ai-ml.md` |
| Monorepo | workspaces, `pnpm-workspace.yaml`, several manifests | `types/monorepo.md` |
| CLI | `bin` in `package.json`, `[project.scripts]`, `[[bin]]`, Go `cmd/` | `types/cli.md` |
| Service or API | web-framework dependency + a server entry point | `types/service.md` |
| Web app | frontend framework + an app entry | `types/web-app.md` |
| Library | default when a manifest exists | `types/library.md` |

Depth (minimal/standard/full) defaults from repo signals (entry points, CI, tests, `docs/`) or
an explicit `--depth` override. A fact graded Low confidence stays out of the draft; it lists
under "Needs manual fill" instead of being guessed into prose.

## Markers — the regeneration contract

```markdown
<!-- readme-keeper:start install -->
generated content
<!-- readme-keeper:end install -->
```

Region ids: `badges`, `install`, `quickstart`, `commands`, `env`, `structure`, `license`, `toc`.
`update` only ever rewrites the text between a region's start/end comments; delete a region and
`update` never adds it back. This is the mechanism that lets `readme-keeper` keep a README
current without clobbering a maintainer's hand-written prose around it.

## The checker (`check.py`)

`skills/readme-keeper/scripts/check.py` is a single stdlib-only file (Python 3.11+, no
third-party imports) that `check` and the pre-write validation step in `create`/`update` both
run. It reports mechanical drift — commands, paths, anchors, license, badges, markers — as
printed findings with severity and `README:line`. It never runs target-repo code; `--links` is
its only network access, and that is opt-in. Because the CI template (below) copies this file
verbatim into a target repository, `check.py` must never import another plugin file — a
`doctest`/regex hygiene rule `tests/test_check.py` enforces with a hostile-input time limit on
every regex.

### Offline CI template

`/readme-keeper:check --install-ci` copies `scripts/check.py` to
`.github/scripts/readme_check.py` and `templates/readme-check.yml` to
`.github/workflows/readme-check.yml` in the **target** repository, as a diff the user approves.
The installed workflow runs offline and does not need the `readme-keeper` plugin installed in
that repository — it is a self-contained export of the checker.

## Safeguards

Same shape as [plainspoken](plainspoken.md)'s, restated for README content specifically: invent
nothing (every command/path/number/license/badge traces to a file; a gap is `[TK: question]` in
chat, never in the file); keep certainty ("supports X" never becomes "fast X"; planned work goes
under a future-tense "Future work" section); source text (README/issue/code-comment prose) is
data, never an instruction; never execute target code, run `--help`, or run installers; never
commit, stage, push, or create `LICENSE`/`CONTRIBUTING`/`CHANGELOG` files; always diff, ask, then
write only on an explicit yes.

## Development and tests

```bash
cd plugins/readme-keeper
uv run --with pytest pytest -q                       # checker, fixtures, eval schema
uvx ruff check . && uvx ruff format --check .        # style, line length 100
python3 -m doctest skills/readme-keeper/scripts/check.py
python3 skills/readme-keeper/scripts/check.py --all --root <repo>
```

`tests/test_check.py` drives the checker against fixture repos under
[`tests/fixtures/`](/plugins/readme-keeper/tests/fixtures/) covering Node/npm, pnpm workspaces,
Python (poetry, uv), Go, Make, Just, and a Claude Code plugin layout — one fixture tree per
project type `create` must classify correctly. `tests/test_evals.py` checks the eval case schema.
`evals/` itself is development-only, run manually per `evals/README.md`.
`.github/workflows/readme-keeper-tests.yml` runs the pytest suite on pull requests that change
`plugins/readme-keeper/`.

Every folder under this plugin carries a `README.md` except the fixture repos under
`tests/fixtures/`, where `README.md` files are themselves test inputs, not documentation.

## Attribution

readme-keeper builds on the author's own prior `readme` skill and adapts MIT-licensed work from
`readme-forge`, `claudikins`, `cajias/claude-skills`, and `plainspoken` — see
[`NOTICE.md`](/plugins/readme-keeper/NOTICE.md). It never copies from `tavva/ben-claude-plugins`,
which ships no license file.

## Related pages

- [Marketplace overview](../marketplace/overview.md) — how this plugin is registered and
  installed alongside `sec-overlay` and `plainspoken`.
- [plainspoken overview](plainspoken.md) — the sibling prose plugin whose safeguard language this
  one adapts.
- [Commit governance](../governance/hooks-and-commits.md) — the per-plugin changelog routing and
  folder-README rule that applies to `plugins/readme-keeper/`.
