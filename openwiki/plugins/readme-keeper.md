---
type: architecture-overview
title: readme-keeper Plugin
description: A four-mode README skill (create, update, check, review) that drafts a README from the code, regenerates only marker-delimited regions, checks it offline for drift, and reviews it against a reader rubric, without inventing facts.
tags: [readme-keeper, readme, documentation, drift-check, plugin]
openwiki:
  roles: [domain]
  change_kinds: [checker-rule, template, lexicon]
  source_paths: [plugins/readme-keeper/skills/readme-keeper/SKILL.md, plugins/readme-keeper/skills/readme-keeper/scripts/check.py, plugins/readme-keeper/templates/readme-check.yml, plugins/readme-keeper/skills/readme-keeper/references/types]
  test_paths: [plugins/readme-keeper/tests]
  invariants: ["check.py never executes target-repo code and never runs install/help commands", "update never edits text outside readme-keeper:start/end markers", "Every regex in check.py must be linear-time (hostile-input limit enforced by tests)"]
  validation_commands: ["cd plugins/readme-keeper && uv run --with pytest pytest -q"]
---

# readme-keeper

`readme-keeper` is one of this marketplace's three distributed plugins (see
[marketplace overview](../marketplace/overview.md)). It writes a README from the code, keeps it
true as the code changes through marker-delimited regions, checks it offline for drift, and
reviews it against a reader rubric — every generated fact traces to a `file:line` in the repo.
Install with `/plugin install readme-keeper@cjbischoff-claude-code-tools`.

## Four modes

[`skills/readme-keeper/SKILL.md`](/plugins/readme-keeper/skills/readme-keeper/SKILL.md) routes a
request to one of four modes:

| Mode | Command | Writes? | What it does |
|---|---|---|---|
| `create` | `/readme-keeper:create` | after approval | Refuses if a README already exists. Inspects the repo (manifests, lockfiles, entry points, CI, tests, `LICENSE`, `docs/`) without executing anything; emits a fact report (`claim`, `file:line`, confidence); classifies the repo type (plugin/marketplace, AI/ML, monorepo, CLI, service, web app, library — first match wins) and a depth (minimal/standard/full); drafts only the sections the project earns; verifies with `check.py`; shows a diff; writes only on yes |
| `update` | `/readme-keeper:update` | after approval | Regenerates only the content between `readme-keeper:start`/`:end` markers; text outside markers is never touched; an unmarked README gets markers proposed first, with no text change |
| `check` | `/readme-keeper:check [--all\|--links\|--prose\|--install-ci]` | never | Offline drift report from `check.py`: commands, paths, anchors, license, badges, markers; `--links`/`--prose` are opt-in extra checks |
| `review` | `/readme-keeper:review [--score]` | never | Reader-rubric critique with P0/P1/P2 severity; `--score` adds a report-only 0-100 score, never iterated to raise it |

```mermaid
flowchart LR
    R[Repo files] --> F["Fact report: claim, file:line, confidence"]
    F --> D[Draft or regenerate marked regions]
    D --> C["check.py: commands, paths, anchors, license, badges, markers"]
    C -->|P0 found| D
    C --> P[Diff + needs-manual-fill list]
    P --> Q{Write?}
    Q -->|yes| W[Write README]
    Q -->|no| S[Stop]
```
*The shared create/update pipeline: every generated claim is checked mechanically before a
diff is ever shown, and nothing is written without an explicit yes.*

## Markers and regions

```markdown
<!-- readme-keeper:start install -->
generated content
<!-- readme-keeper:end install -->
```

Region ids: `badges`, `install`, `quickstart`, `commands`, `env`, `structure`, `license`, `toc`.
Delete a region and `update` never adds it back — the marker's absence is the opt-out signal.

## The offline checker (`check.py`)

[`skills/readme-keeper/scripts/check.py`](/plugins/readme-keeper/skills/readme-keeper/scripts/check.py)
is one stdlib file (Python 3.11+, no runtime dependencies) that every mode calls into for
mechanical verification — commands that don't resolve, paths that don't exist, anchors that
don't match a heading, a license badge that doesn't match `LICENSE`, and marker consistency. It
never runs target-repo code; `--links` is the only network access, and it is opt-in. Because the
CI template ([below](#ci-template)) copies this single file into a target repository, it must
never import another plugin file — `check.py` stays fully self-contained. Every regex inside it
must be linear-time; `tests/` enforce this with a hostile-input limit.

## Type references

`/readme-keeper:create` classifies the target repository against
[`references/types/`](/plugins/readme-keeper/skills/readme-keeper/references/types/) in
precedence order: a Claude Code plugin or marketplace (`.claude-plugin/plugin.json` or
`marketplace.json` present — this marketplace itself would classify here), an AI/ML project, a
monorepo, a CLI, a service/API, a web app, else a library (the default). Each type reference
holds slot descriptions for what a README in that category should cover — never sample facts to
copy in.

## CI template

`/readme-keeper:check --install-ci` copies `check.py` to `.github/scripts/readme_check.py` and
[`templates/readme-check.yml`](/plugins/readme-keeper/templates/readme-check.yml) to
`.github/workflows/readme-check.yml` in the *target* repository, as a diff the user approves.
The installed workflow runs offline and does not need the plugin installed to keep working —
this is the same pattern [`sec-overlay-tests.yml`](../plugins/sec-overlay/developing-the-skill.md)
uses to gate this marketplace's own CI, just packaged for a consumer's repo instead.

## What it will not do

Invent a license, badge, metric, command, or URL; run the target project's code or install
commands; commit or push; edit text outside markers during `update`.

## Attribution

Builds on the author's own `readme` skill and adapts MIT-licensed work from readme-forge,
claudikins, cajias/claude-skills, and this marketplace's own
[plainspoken](plainspoken.md). See [`NOTICE.md`](/plugins/readme-keeper/NOTICE.md) for every
adapted file and its license; never copy text from `tavva/ben-claude-plugins`, which ships no
license file.

## Change navigation

- **When to consult this page:** adding a repo-type reference, changing a marker region, editing
  `check.py`'s drift rules, or changing the CI template.
- **Extension points:** a new region id needs a marker pair convention plus a `check.py` rule
  that validates it; a new repo type needs a `references/types/<name>.md` file plus a
  precedence-order row in `SKILL.md` and this page.
- **Scope boundary:** `evals/` is development-only, run manually per `evals/README.md`; the
  fixture repos under `tests/fixtures/` (various manifest ecosystems: npm, pnpm workspace,
  poetry, uv, Go, Make, Just) are test inputs for `check.py`, not product code — their own
  `README.md` files are fixtures, not documentation to maintain.
- **Focused tests:** `plugins/readme-keeper/tests/` (checker behavior against the fixture repos,
  eval-case JSON schema).
- **Minimal validation:** `cd plugins/readme-keeper && uv run --with pytest pytest -q`.
- **Governance:** shipping-file changes bump `plugin.json`'s version per the
  [version-bump rule](../marketplace/validation-and-versioning.md); changes under
  `plugins/readme-keeper/` route to that plugin's own `CHANGELOG.md` — see
  [commit governance](../governance/hooks-and-commits.md).
