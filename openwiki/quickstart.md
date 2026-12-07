---
type: quickstart
title: cjbischoff-claude-code-tools Wiki Quickstart
description: Entry point to the wiki for the cjbischoff-claude-code-tools Claude Code plugin marketplace, with a map of every section and a task-routing table from engineering intent to owning pages, source, tests, and validation.
tags: [quickstart, navigation, marketplace, sec-overlay, plainspoken, readme-keeper]
---

# cjbischoff-claude-code-tools wiki

This repository is a **Claude Code plugin marketplace** — a distribution and governance system,
not an application server. It has no HTTP API, no database, and no production runtime. It ships
three plugins from `plugins/`: [`sec-overlay`](plugins/sec-overlay/overview.md) (an agentic
security-audit harness), [`plainspoken`](plugins/plainspoken/overview.md) (a writing/editing
skill), and [`readme-keeper`](plugins/readme-keeper/overview.md) (a README generator and drift
checker). Read this page first; it links to everything else.

## Map

- **[marketplace/](marketplace/overview.md)** — the manifest contract, plugin directory layout,
  install path, `${CLAUDE_PLUGIN_ROOT}` resolution, `claude plugin validate .`, and the
  automatic plugin-version-bump rule.
  - [Overview](marketplace/overview.md) — `marketplace.json`, `plugin.json`, install/discovery.
  - [Validation and versioning](marketplace/validation-and-versioning.md) — the validate command
    and the semver bump rule, including which mechanism actually checks it.
- **[governance/](governance/hooks-and-commits.md)** — commit rules and every gate that
  enforces them.
  - [Hooks and commits](governance/hooks-and-commits.md) — branch naming, Conventional Commits,
    the prek doc-update-guard, the GitHub ruleset, and a legacy skill-local hook.
  - [Code review](governance/code-review.md) — CodeRabbit's comment-only role and warning-mode
    pre-merge checks.
- **[plugins/sec-overlay/](plugins/sec-overlay/overview.md)** — the agentic security-audit
  plugin, in depth.
  - [Overview](plugins/sec-overlay/overview.md) — the four principles, three-folder
    architecture, and the four cross-cutting invariants.
  - [Pipeline](plugins/sec-overlay/pipeline.md) — the full phase order, the phase-adversary
    gate, tuning knobs, and multi-pass campaigns.
  - [Agents](plugins/sec-overlay/agents.md) — every LLM prompt, producer vs. adversary, and the
    investigate gate ladder.
  - [Helpers](plugins/sec-overlay/helpers.md) — the deterministic Python core, the tool-receipt
    gate, and the module map.
  - [References](plugins/sec-overlay/references.md) — the rule book: prompt constants, schemas,
    crypto policy.
  - [Running an audit](plugins/sec-overlay/running-an-audit.md) — the smoke scan vs. the full
    agentic audit vs. the CI review mode, preflight, and env-only test failures.
  - [Developing the skill](plugins/sec-overlay/developing-the-skill.md) — tests, linting, the
    bench harness.
  - [Cross-repo correlation](plugins/sec-overlay/cross-repo-correlation.md) — the optional
    multi-repo capability.
- **[plugins/plainspoken/](plugins/plainspoken/overview.md)** — a writing/editing skill: six
  modes (interview, rewrite, review, deep, brief, lint), a stdlib `lint.py` diagnostic, and four
  read-only deep-review lens agents.
- **[plugins/readme-keeper/](plugins/readme-keeper/overview.md)** — a README generator and
  drift checker: create/update/check/review modes, marker-delimited generated regions, and a
  stdlib `check.py` offline checker with a CI template.
- **[operations/](operations/security-automation.md)** — repository-level security automation
  and how this repo runs its own tooling.
  - [Security automation](operations/security-automation.md) — dependency review, Dependabot,
    CodeQL default setup, secret scanning, SHA pinning, least-privilege tokens.
  - [Cursor CodeGuard rules](operations/cursor-codeguard-rules.md) — the one always-on
    `.cursor/rules/` rule and the 20-rule family that preceded it.
  - [OpenWiki refresh](operations/openwiki-refresh.md) — how this wiki itself gets regenerated.

## Task-routing table

| I want to... | Read | Source entrypoints / symbols | Focused tests | Minimal validation |
|---|---|---|---|---|
| Install this marketplace and a plugin | [Marketplace overview](marketplace/overview.md) | `.claude-plugin/marketplace.json`, `plugins/<name>/.claude-plugin/plugin.json` | — | `claude plugin validate .` |
| Add a new plugin | [Marketplace overview](marketplace/overview.md), [Validation and versioning](marketplace/validation-and-versioning.md) | copy `docs/templates/plugin/` to `plugins/<name>/`, fill its `{{PLACEHOLDER}}`s, add a `marketplace.json` entry | — | `claude plugin validate .` |
| Bump a plugin's version correctly | [Validation and versioning](marketplace/validation-and-versioning.md) | `plugins/<name>/.claude-plugin/plugin.json`'s `version` field | — | CodeRabbit's `plugin-version-bump` warning on the PR |
| Make any tracked-file change without breaking a hook | [Hooks and commits](governance/hooks-and-commits.md) | `scripts/hooks/pre-commit-check.sh`, `scripts/hooks/commit-msg-check.sh` | `scripts/hooks/test-pre-commit-check.sh`, `scripts/hooks/test-commit-msg-check.sh` | `bash scripts/hooks/test-pre-commit-check.sh && bash scripts/hooks/test-commit-msg-check.sh` |
| Understand what CodeRabbit will flag | [Code review](governance/code-review.md) | `.coderabbit.yaml` | — | open the PR, wait for the walkthrough comment (`gh pr view <n> --comments`) |
| Run a fast smoke scan of a target | [Running an audit](plugins/sec-overlay/running-an-audit.md) | `sec_overlay.cli.run_scan`, `rules/smoke.yaml` | `helpers/tests/test_cli.py`, `test_cli_e2e.py` | `uv run python -m sec_overlay.cli scan --target <T> --config rules/smoke.yaml --sha <sha>` from `helpers/` |
| Run a full agentic audit | [Pipeline](plugins/sec-overlay/pipeline.md), [Running an audit](plugins/sec-overlay/running-an-audit.md) | `SKILL.md`, skill `CLAUDE.md` §2-3, `sec_overlay.phases.PHASE_TABLE` | `helpers/tests/test_preflight.py`, `test_phases.py`, `test_wiring.py` | `uv run python -m sec_overlay.preflight` first, then follow `SKILL.md`'s generated phase table |
| Run sec-overlay as a CI pull-request check | [Running an audit](plugins/sec-overlay/running-an-audit.md#review-mode-and-the-github-action) | `plugins/sec-overlay/action.yml`, `sec_overlay.cli review`, `pr_poster.py` | `helpers/tests/test_review_tracer.py`, `test_pr_poster.py` | `uv run python -m sec_overlay.cli review --base <ref> --head <ref> --root <repo>` from `helpers/` |
| Change the tool-receipt gate | [Helpers](plugins/sec-overlay/helpers.md#the-tool-receipt-gate) | `helpers/sec_overlay/evidence.py`, `findings_gate.py` | `helpers/tests/test_finding_schema.py`, `test_contracts.py` | `uv run pytest tests/test_finding_schema.py tests/test_contracts.py -q` |
| Edit an agent prompt or the phase order | [Agents](plugins/sec-overlay/agents.md#editing-rules), [Pipeline](plugins/sec-overlay/pipeline.md) | `agents/*.md`, `helpers/sec_overlay/phases.py`'s `PHASE_TABLE`, `phase_docs.py` | `helpers/tests/test_wiring.py`, `test_docs_invariants.py`, `test_phase_docs.py` | `uv run pytest tests/test_wiring.py tests/test_docs_invariants.py -q`; run `uv run python -m sec_overlay.phase_docs --write` after any `PHASE_TABLE` change |
| Add a new attack class | [Agents — classes/](plugins/sec-overlay/agents.md#classes--cwe-class-extension-prompts), [References](plugins/sec-overlay/references.md) | `references/attack-classes.md`, `agents/classes/<key>.md`, `helpers/sec_overlay/clsmap.py` | `helpers/tests/test_wiring.py`, `test_clsmap.py` | `uv run pytest tests/test_wiring.py tests/test_clsmap.py -q` |
| Loosen or tighten crypto policy | [References](plugins/sec-overlay/references.md#machine-checked-policy-and-schemas) | `references/approved-crypto-algorithms.yaml`, `helpers/sec_overlay/crypto_policy.py` | `helpers/tests/test_crypto_policy.py` | `uv run pytest tests/test_crypto_policy.py -q` — requires sign-off per the editing rules |
| Correlate findings across multiple repos | [Cross-repo correlation](plugins/sec-overlay/cross-repo-correlation.md) | `helpers/sec_overlay/correlate/cli.py` | `helpers/tests/test_correlate_*.py` (8 files) | `python -m sec_overlay.correlate --manifest <m.json> --out <dir>` |
| Run the full sec-overlay test suite | [Developing the skill](plugins/sec-overlay/developing-the-skill.md) | `helpers/pyproject.toml` | all 98 files under `helpers/tests/` | `uv run pytest -q` from `helpers/` |
| Change plainspoken's lint rules or a mode | [plainspoken overview](plugins/plainspoken/overview.md) | `skills/plainspoken/scripts/lint.py`, `skills/plainspoken/references/*.md` | `plugins/plainspoken/tests/test_lint.py` | `cd plugins/plainspoken && uv run --with pytest pytest -q` |
| Change readme-keeper's checker or a project-type template | [readme-keeper overview](plugins/readme-keeper/overview.md) | `skills/readme-keeper/scripts/check.py`, `skills/readme-keeper/references/types/*.md` | `plugins/readme-keeper/tests/test_check.py` | `cd plugins/readme-keeper && uv run --with pytest pytest -q` |
| Add or change a Cursor secure-coding rule | [Cursor CodeGuard rules](operations/cursor-codeguard-rules.md) | `.cursor/rules/codeguard-*.mdc` | — | CodeRabbit's `codeguard-reference-audit` finishing-touch on the PR |
| Change a GitHub Actions workflow | [Security automation](operations/security-automation.md) | `.github/workflows/*.yml` | — | `.github/workflows/**` CodeRabbit path instruction (SHA pin + least-privilege `permissions`) |
| Refresh the wiki itself | [OpenWiki refresh](operations/openwiki-refresh.md) | `openwiki/INSTRUCTIONS.md`, `.openwikiignore`, `scripts/openwiki-history-digest.sh` | — | `openwiki code --update --print`, or dispatch the `OpenWiki Update` workflow |

## The sec-overlay pipeline in one sentence

Cheap mechanical tools (semgrep, CodeQL, ast-grep, secrets scanning) find *candidates*; sonnet
LLM agents investigate whether each candidate is real through a gate ladder; opus adversaries
on a different model family try to refute every survivor; and a finding can only reach
`confirmed` with a recorded mechanical tool receipt — LLM reasoning alone never confirms. See
[pipeline](plugins/sec-overlay/pipeline.md) for the full phase order and
[agents](plugins/sec-overlay/agents.md) for the producer-vs-adversary mechanics behind it.

## Backlog — deliberate deferrals

These areas are intentionally out of scope or documented only at the depth needed to orient a
reader, with the reason and source anchor:

- **`docs/superpowers/` and `plugins/sec-overlay/skills/sec-overlay/docs/plans/` +
  `docs/superpowers/`** — historical design specs and implementation plans (e.g.
  `docs/superpowers/specs/2026-08-11-port-sec-overlay-design.md`,
  `plugins/sec-overlay/skills/sec-overlay/docs/plans/2026-08-07-cross-repo-correlation-design.md`).
  Cited in this wiki for *why* a capability exists (see
  [cross-repo correlation](plugins/sec-overlay/cross-repo-correlation.md)), never treated as
  authoritative over current code — per the brief's source-precedence rule, a dated plan never
  overrides current code.
- **`plugins/sec-overlay/skills/sec-overlay/docs/dogfooding/` and `.../docs/gsd/`** — excluded
  by `.openwikiignore`; not walked or documented.
- **`**/fixtures/**` and `**/fixtures_struct/**`** — test-input fixtures across plugins (sec-overlay's
  intentionally vulnerable `helpers/fixtures/`, readme-keeper's nine sample-repo
  `tests/fixtures/<shape>/`), excluded from OpenWiki, from CodeRabbit review, and — for
  sec-overlay's — from CodeQL's default-setup scan (seeded findings would bury real ones, or in
  readme-keeper's case the sample READMEs are test input, not documentation). This wiki documents
  their existence and purpose only, never their contents; see [`SECURITY.md`](/SECURITY.md)'s
  "Test fixtures" note for the sec-overlay rationale.
- **`helpers/bench/corpus_seed/`** — a committed, dev-only labelled corpus (public-app
  advisories, dep-CVE lockfiles, synthetic entries) for the
  [bench harness](plugins/sec-overlay/developing-the-skill.md#the-bench-harness-dev-only-not-part-of-an-audit)
  and its CI detection-regression gate; never part of an audit run and never a source of
  findings a real scan would use.
- **sec-overlay's `review_*` module family, `cvss4_data.py`, and the architecture/threat-model
  C4+DFD redesign** (`diagram_gate.py`, `ste_lint.py`, `route_census.py`,
  `dependency_sinks.py`) — real, shipped internal mechanism behind the `sec-overlay review` CLI
  mode and the `arch-gate`/`tm-gate` phases (see [pipeline](plugins/sec-overlay/pipeline.md) and
  [running an audit](plugins/sec-overlay/running-an-audit.md#review-mode-and-the-github-action)
  for the depth this wiki covers); full per-module internals are left to each module's own
  docstring and `helpers/README.md` rather than duplicated here.
- **The top-level `/skills/` directory** (`skills/mermaid-diagrams/`, `skills/write-connector/`)
  — this is **OpenWiki's own** tooling-authoring skill library, unrelated to any distributed
  plugin's own `skills/<name>/` directory. It is untracked in the root README's Directory Guide
  and not referenced by `marketplace.json` or any `plugin.json`. Out of scope for this
  marketplace/governance/plugins wiki.
- **GitHub ruleset configuration** — referenced throughout (see
  [hooks and commits](governance/hooks-and-commits.md#the-github-ruleset-on-main)) but is a
  server-side GitHub setting, not a file in this repository; described qualitatively from the
  root README/CLAUDE.md's own statements about it.
