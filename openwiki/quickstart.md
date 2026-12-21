---
type: quickstart
title: cjbischoff-claude-code-tools Wiki Quickstart
description: Entry point to the wiki for the cjbischoff-claude-code-tools Claude Code plugin marketplace, with a map of every section and a task-routing table from engineering intent to owning pages, source, tests, and validation.
tags: [quickstart, navigation, marketplace, sec-overlay]
---

# cjbischoff-claude-code-tools wiki

This repository is a **Claude Code plugin marketplace** — a distribution and governance system,
not an application server. It has no HTTP API, no database, and no production runtime. It ships
three plugins from `plugins/`: [`sec-overlay`](plugins/sec-overlay/overview.md) (an agentic
security-audit harness), [`plainspoken`](plugins/plainspoken.md) (a prose
draft/rewrite/review/lint skill), and [`readme-keeper`](plugins/readme-keeper.md) (a README
writer and drift checker). Read this page first; it links to everything else.

## Map

- **[marketplace/](marketplace/overview.md)** — the manifest contract, plugin directory layout,
  install path, `${CLAUDE_PLUGIN_ROOT}` resolution, `claude plugin validate .`, and the
  automatic plugin-version-bump rule.
  - [Overview](marketplace/overview.md) — `marketplace.json`, `plugin.json`, install/discovery,
    the three distributed plugins, and the new-plugin-from-template workflow.
  - [Validation and versioning](marketplace/validation-and-versioning.md) — the validate command
    and the semver bump rule, including which mechanism actually checks it.
- **[governance/](governance/hooks-and-commits.md)** — commit rules and every gate that
  enforces them.
  - [Hooks and commits](governance/hooks-and-commits.md) — branch naming, Conventional Commits,
    the prek doc-update-guard, the GitHub ruleset, and a legacy skill-local hook.
  - [Code review](governance/code-review.md) — CodeRabbit's comment-only role and warning-mode
    pre-merge checks.
- **[plugins/sec-overlay/](plugins/sec-overlay/overview.md)** — the deepest plugin, in detail.
  - [Overview](plugins/sec-overlay/overview.md) — the four principles, three-folder
    architecture, and the four cross-cutting invariants.
  - [Pipeline](plugins/sec-overlay/pipeline.md) — the full 28-phase order, the phase-adversary
    gate, the terminal artifact-gate/artifact-review/artifact-consistency chain, tuning knobs,
    and multi-pass campaigns.
  - [Agents](plugins/sec-overlay/agents.md) — every LLM prompt, producer vs. adversary, the
    investigate gate ladder, and the separate diff-scoped review-mode agents.
  - [Helpers](plugins/sec-overlay/helpers.md) — the deterministic Python core, the tool-receipt
    gate, and the module map.
  - [References](plugins/sec-overlay/references.md) — the rule book: prompt constants, schemas,
    crypto policy.
  - [Running an audit](plugins/sec-overlay/running-an-audit.md) — the smoke scan, the full
    agentic audit, the deterministic `cli audit` driver, the diff-scoped `review` mode, preflight,
    and the one remaining env-only test failure.
  - [Developing the skill](plugins/sec-overlay/developing-the-skill.md) — tests, linting, the
    bench harness.
  - [Cross-repo correlation](plugins/sec-overlay/cross-repo-correlation.md) — the optional
    multi-repo capability.
- **[plugins/plainspoken](plugins/plainspoken.md)** — the prose-editing plugin: six modes, four
  deep-review lens agents, the stdlib lint script.
- **[plugins/readme-keeper](plugins/readme-keeper.md)** — the README plugin: four modes, the
  marker-based regeneration contract, the stdlib checker, and the offline CI template it
  installs into a target repository.
- **[operations/](operations/security-automation.md)** — repository-level security automation
  and how this repo runs its own tooling.
  - [Security automation](operations/security-automation.md) — dependency review, Dependabot,
    CodeQL default setup, secret scanning, SHA pinning, least-privilege tokens.
  - [Cursor CodeGuard rules](operations/cursor-codeguard-rules.md) — the single always-applied
    `.cursor/rules/` secure-coding rule.
  - [OpenWiki refresh](operations/openwiki-refresh.md) — how this wiki itself gets regenerated,
    including the `.openwiki-history.md` change digest.

## Task-routing table

| I want to... | Read | Source entrypoints / symbols | Focused tests | Minimal validation |
|---|---|---|---|---|
| Install this marketplace and a plugin | [Marketplace overview](marketplace/overview.md) | `.claude-plugin/marketplace.json`, `plugins/<name>/.claude-plugin/plugin.json` | — | `claude plugin validate .` |
| Add a new plugin | [Marketplace overview](marketplace/overview.md), [Validation and versioning](marketplace/validation-and-versioning.md) | copy `docs/templates/plugin/` to `plugins/<name>/`, fill `{{PLACEHOLDER}}`s, add a `marketplace.json` entry | — | `claude plugin validate .` |
| Bump a plugin's version correctly | [Validation and versioning](marketplace/validation-and-versioning.md) | `plugins/<name>/.claude-plugin/plugin.json`'s `version` field | — | CodeRabbit's `plugin-version-bump` warning on the PR |
| Make a repo-level change without breaking a hook | [Hooks and commits](governance/hooks-and-commits.md) | `scripts/hooks/pre-commit-check.sh`, `scripts/hooks/commit-msg-check.sh` | `scripts/hooks/test-pre-commit-check.sh`, `scripts/hooks/test-commit-msg-check.sh` | `bash scripts/hooks/test-pre-commit-check.sh && bash scripts/hooks/test-commit-msg-check.sh` |
| Make a plugin-only change without breaking a hook | [Hooks and commits](governance/hooks-and-commits.md#the-doc-update-guard-pre-commit-checksh) | same hook script — per-plugin `CHANGELOG.md` routing, not the root docs | `scripts/hooks/test-pre-commit-check.sh` | same as above |
| Understand what CodeRabbit will flag | [Code review](governance/code-review.md) | `.coderabbit.yaml` | — | open the PR, wait for the walkthrough comment (`gh pr view <n> --comments`) |
| Run a fast smoke scan of a target | [Running an audit](plugins/sec-overlay/running-an-audit.md) | `sec_overlay.cli.run_scan`, `rules/smoke.yaml` | `helpers/tests/test_cli.py`, `test_cli_e2e.py` | `uv run python -m sec_overlay.cli scan --target <T> --config rules/smoke.yaml --sha <sha>` from `helpers/` |
| Run a full agentic audit | [Pipeline](plugins/sec-overlay/pipeline.md), [Running an audit](plugins/sec-overlay/running-an-audit.md) | `SKILL.md`, skill `CLAUDE.md` §2 | `helpers/tests/test_preflight.py`, `test_wiring.py`, `test_driver.py` | `uv run python -m sec_overlay.preflight` first, then follow `SKILL.md` phase order (or `cli audit` as the deterministic driver) |
| Review only a diff / wire up PR review in CI | [Running an audit — diff-scoped review](plugins/sec-overlay/running-an-audit.md#diff-scoped-review-review) | `sec_overlay.cli review`, `action.yml`, `sec_overlay.pr_poster` | `helpers/tests/test_review_tracer.py`, `test_review_live.py`, `test_pr_poster.py` | `uv run python -m sec_overlay.cli review --base <ref> --root <T>` from `helpers/` |
| Change the tool-receipt gate | [Helpers](plugins/sec-overlay/helpers.md#the-tool-receipt-gate) | `helpers/sec_overlay/evidence.py`, `findings_gate.py` | `helpers/tests/test_finding_schema.py`, `test_contracts.py` | `uv run pytest tests/test_finding_schema.py tests/test_contracts.py -q` |
| Edit an agent prompt | [Agents](plugins/sec-overlay/agents.md#editing-rules) | `agents/*.md`, `agents/README.md` | `helpers/tests/test_wiring.py`, `test_docs_invariants.py` | `uv run pytest tests/test_wiring.py tests/test_docs_invariants.py -q`; update `agents/README.md` in the same commit |
| Add or change a `PHASE_TABLE` phase | [Pipeline](plugins/sec-overlay/pipeline.md) | `helpers/sec_overlay/phases.py` (`PHASE_TABLE`), `driver.py` | `helpers/tests/test_phases.py`, `test_driver.py`, `test_phase_docs.py` | `uv run pytest tests/test_phases.py tests/test_driver.py tests/test_phase_docs.py -q`, then `python -m sec_overlay.phase_docs --write` to regenerate the generated phase-table blocks |
| Add a new attack class | [Agents — classes/](plugins/sec-overlay/agents.md#classes--cwe-class-extension-prompts), [References](plugins/sec-overlay/references.md) | `references/attack-classes.md`, `agents/classes/<key>.md`, `helpers/sec_overlay/clsmap.py` | `helpers/tests/test_wiring.py`, `test_clsmap.py` | `uv run pytest tests/test_wiring.py tests/test_clsmap.py -q` |
| Loosen or tighten crypto policy | [References](plugins/sec-overlay/references.md#machine-checked-policy-and-schemas) | `references/approved-crypto-algorithms.yaml`, `helpers/sec_overlay/crypto_policy.py` | `helpers/tests/test_crypto_policy.py` | `uv run pytest tests/test_crypto_policy.py -q` — requires sign-off per the editing rules |
| Correlate findings across multiple repos | [Cross-repo correlation](plugins/sec-overlay/cross-repo-correlation.md) | `helpers/sec_overlay/correlate/cli.py` | `helpers/tests/test_correlate_*.py` (8 files) | `python -m sec_overlay.correlate --manifest <m.json> --out <dir>` |
| Run the full sec-overlay test suite | [Developing the skill](plugins/sec-overlay/developing-the-skill.md) | `helpers/pyproject.toml` | all 142 files under `helpers/tests/` | `uv run pytest -q` from `helpers/` (1 env-only failure expected on a clean checkout — the unvendored semgrep clone) |
| Change plainspoken's lint rules | [plainspoken overview](plugins/plainspoken.md) | `skills/plainspoken/scripts/lint.py`, `skills/plainspoken/references/tells.md` | `plugins/plainspoken/tests/test_lint.py` | `cd plugins/plainspoken && uv run --with pytest pytest -q` |
| Change readme-keeper's drift checks | [readme-keeper overview](plugins/readme-keeper.md) | `skills/readme-keeper/scripts/check.py` | `plugins/readme-keeper/tests/test_check.py` | `cd plugins/readme-keeper && uv run --with pytest pytest -q` |
| Add or change a Cursor secure-coding rule | [Cursor CodeGuard rules](operations/cursor-codeguard-rules.md) | `.cursor/rules/*.mdc` | — | CodeRabbit's `codeguard-reference-audit` finishing-touch on the PR |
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
- **`**/fixtures/**` and `**/fixtures_struct/**`** — intentionally vulnerable detector-test
  fixtures (e.g. `helpers/fixtures/`), excluded from OpenWiki, from CodeRabbit review, and from
  CodeQL's default-setup scan (all three for the same reason: seeded findings would bury real
  ones). They exist to exercise the harness's own detectors in `helpers/tests/`; see
  [`SECURITY.md`](/SECURITY.md)'s "Test fixtures" note — this wiki documents their existence and
  purpose only, never their contents.
- **The top-level `/skills/` directory** (`skills/mermaid-diagrams/`, `skills/write-connector/`)
  — this is **OpenWiki's own** tooling-authoring skill library, unrelated to the distributed
  `sec-overlay` plugin's `plugins/sec-overlay/skills/sec-overlay/`. It is untracked in the root
  README's Directory Guide and not referenced by `marketplace.json` or any `plugin.json`. Out of
  scope for this marketplace/governance/sec-overlay wiki.
- **GitHub ruleset configuration** — referenced throughout (see
  [hooks and commits](governance/hooks-and-commits.md#the-github-ruleset-on-main)) but is a
  server-side GitHub setting, not a file in this repository; described qualitatively from the
  root README/CLAUDE.md's own statements about it.
- **`.planning/`** — archived GSD (planning-tool) records for milestones v5.0 through v5.2, plus
  ingested design-doc intel. GSD is no longer used; the root README states plainly that these
  files "are not maintained" and `STATE.md` shows only the last GSD session, not current work.
  Not documented beyond this note — treat `docs/superpowers/` and `docs/decisions/` as the live
  design-rationale sources instead.
- **`.omp/AGENTS.md`** (repo root, and one per plugin/skill depth) — native-priority `omp` context
  wrappers that `@import` the corresponding `CLAUDE.md`, so the third-party `omp` tool discovers
  this repository's governance rules at priority 100. Mentioned here for completeness; not a
  distinct governance mechanism from the `CLAUDE.md` files it imports.
- **sec-overlay's bench-harness internals** (`bench/aacr_adapter.py`, `bench/ocr_ingest.py`, the
  headless `bench/driver.py`, `bench/tally.py`'s f1/cost/latency scorecard) — summarized at the
  level of "what the harness does and how to run it" in
  [developing the skill](plugins/sec-overlay/developing-the-skill.md#the-bench-harness-dev-only-not-part-of-an-audit);
  not walked module-by-module, since none of it runs during a real audit.
- **sec-overlay's diff-scoped `review` mode internals** (the full prepare/dispatch/consume
  protocol, the reflection-filter contract, token-budget tuning) — documented at the
  what-it-does-and-how-to-invoke-it level in
  [running an audit](plugins/sec-overlay/running-an-audit.md#diff-scoped-review-review) and
  [agents](plugins/sec-overlay/agents.md#diff-scoped-review-mode-agents-separate-from-the-full-audit-pipeline-above);
  the full multi-step protocol lives in `SKILL.md`'s "Diff-scoped review" section for an agent
  that needs to drive it directly.
