---
type: architecture-overview
title: sec-overlay Audit Pipeline
description: The full phase order of a sec-overlay audit pass, the phase-adversary gate mechanism, the tuning knobs, and the multi-pass campaign model.
tags: [sec-overlay, pipeline, phases, phase-adversary, multi-pass]
---

# sec-overlay audit pipeline

One audit pass runs a fixed phase order, driven by the main agent following
[`SKILL.md`](/plugins/sec-overlay/skills/sec-overlay/SKILL.md) (the full playbook; this page is
the map). Deterministic steps run `uv run python -m sec_overlay.<module>` from
`skills/sec-overlay/helpers/`; agent steps spawn a subagent with the named `agents/*.md` prompt,
substituting tokens like `{{TARGET}}`/`{{WORKSPACE}}`/`{{ATTACK_CLASS}}`. Every phase is recorded
with `record_stage(<WS>, "<phase>")` so an interrupted run can resume — a phase is only "done"
when all its outputs exist **and** `record_stage` ran, never inferred from one file's presence.

## The full phase order

The orchestrator drives two kinds of steps: five that always run but are not resumable
"rows" (preflight, begin-pass, C1 context-ingest, the Tier-1 graph build, and the cluster pass),
and the 28-entry `sec_overlay.phases.PHASE_TABLE` — the single source of within-run order, read
and resumed phase-by-phase via `record_stage`. `phase_docs.py` renders this exact table into
`SKILL.md`, `README.md`, `agents/README.md`, and `helpers/README.md`, and
`tests/test_phase_docs.py` fails the build if any of them drifts from `PHASE_TABLE` — so this
page states the table once, grounded in that same generator, rather than hand-duplicating it.

```mermaid
flowchart TD
    P0["preflight / begin-pass<br/>tools + CodeQL packs present? pin SHA"] --> C1(("C1 context-ingest to context-adversary<br/>repo docs as UNTRUSTED"))
    C1 --> T1["T1 graph build<br/>Tier-1 substrate, LLM-free"]
    T1 --> RC["1 route-census<br/>code-derived, independent of recon"]
    RC --> RECON(("2 recon"))
    RECON --> RG["3 recall-gate<br/>unmentioned census routes/classes to ledger"]
    RG --> ARCH(("4 architecture"))
    ARCH --> AG["5 arch-gate<br/>diagram_gate + ste_lint, deterministic"]
    AG --> TM(("6 threat_model"))
    TM --> TMG["7 tm-gate<br/>diagram_gate + ste_lint + duplication check"]
    TMG --> PRE["8 prefilter<br/>semgrep+codeql+sca+secrets, never-silent"]
    PRE --> INV(("9 investigate<br/>parallel per class, loop-until-dry"))
    INV --> FG["10 findings-gate"]
    FG --> DED["11 dedupe<br/>refactor-resistant fingerprint"]
    DED --> LAD(("12-14 critic to judge to validate, opus refutes"))
    LAD --> TR(("15 trace<br/>reachability verdict"))
    TR --> CAL["16 calibrate<br/>risk_score 1-10"]
    CAL --> PAT(("17 patch"))
    PAT --> VFIX(("18 validate-fix<br/>architect + pentester personas"))
    VFIX --> VER["19 verify<br/>apply patch to COPY, re-scan"]
    VER --> DN["20 demote-noise"]
    DN --> RT(("21 redteam to redteam-adversary"))
    RT --> REP["22 report<br/>report.sarif + report.md"]
    REP --> SS["23 selfscore"]
    SS --> PRV(("24 prove, opt-in<br/>only out-of-tree code execution"))
    PRV --> AGATE["25 artifact-gate<br/>deterministic report self-check"]
    AGATE --> AREV(("26 artifact-review<br/>opus, claim vs evidence over the report"))
    AREV --> ACONS["27 artifact-consistency"]
    ACONS --> POST["28 postflight<br/>durable prior_context.json, final phase"]
```
*One audit pass. Rectangles are deterministic Python steps; rounded nodes spawn an LLM agent.
Grounded in `sec_overlay/phases.py`'s `PHASE_TABLE` and `SKILL.md`'s generated phase-table
block and phase notes.*

| # | Phase | Kind | Runs | Writes |
|---|---|---|---|---|
| — | Preflight, begin-pass | deterministic | `sec_overlay.preflight`, `sec_overlay.state.begin_pass` | tool/pack report; pins SHA, increments pass counter — alongside `PHASE_TABLE`, not rows in it |
| — | C1 context-ingest | agent | `agents/context-ingest.md` (sonnet) → `agents/context-adversary.md` (opus) | `kb/context.json` — also alongside `PHASE_TABLE` |
| — | T1 Tier-1 substrate | deterministic | `sec_overlay.graph build` (no LLM) | `kb/graph.json` — structural index + call-edge heuristic + OSV/secrets/crypto facts |
| 1 | route-census | deterministic | `sec_overlay.route_census` (no LLM) | `kb/route-census.json` — route inventory derived from source, never from recon's output |
| 2 | recon | agent | `agents/recon.md` (sonnet) | `kb/scan-profile.json`; may spawn `agents/phase-adversary.md` per `adversary_depth` |
| 3 | recall-gate | deterministic | `sec_overlay.route_control` / coverage ledger (no LLM) | `kb/gates/recall-gate.json` — logs any census route/catalog class recon never named |
| 4 | architecture | agent | `agents/architecture.md` (sonnet) | `architecture/arc42.md` + `architecture/container-diagram.mmd` (C4-style) |
| 5 | arch-gate | deterministic | `sec_overlay.diagram_gate` + `sec_overlay.ste_lint` (no LLM) | `kb/gates/arch-gate.json`; halts the pipeline on a diagram-cap or prose violation |
| 6 | threat_model | agent | `agents/threat-model.md` (sonnet) | `threat-model/threat-model.md` + `threat-model/dfd.mmd` (STRIDE findings + hunt list) |
| 7 | tm-gate | deterministic | same checks as arch-gate, plus a duplication check against `arc42.md` | `kb/gates/tm-gate.json` |
| 8 | prefilter | deterministic | `sec_overlay.prefilter.run_prefilter` (no LLM) | candidate findings via semgrep+codeql+sca+secrets, run concurrently, never-silent |
| 9 | investigate | agent | `agents/investigate.md` (sonnet, parallel per attack class) | `raw` / `rejected` findings; loops until saturated or capped |
| 10 | findings-gate | deterministic | `sec_overlay.findings_gate` (no LLM) | schema + tool-receipt validation, right after investigate |
| 11 | dedupe | deterministic | `sec_overlay.dedupe` (no LLM) | merges exact collisions, stamps refactor-resistant fingerprint |
| 12-14 | critic → judge → validate | agent | `agents/critic.md` (sonnet) → `agents/judge.md` (cheap, tool-free) → `agents/validate.md` (opus, different family) | `confirmed` / `rejected` |
| 15 | trace | agent | `agents/trace.md` (opus) | backward-traces sink→entry; sets `reachability` verdict + blocker |
| 16 | calibrate | deterministic | `sec_overlay.calibrate` (no LLM) | `risk_score` 1-10 |
| 17 | patch | agent | `agents/patch.md` (opus) | `patch_diff` on a throwaway copy |
| 18 | validate-fix | agent | `agents/validate-fix.md` (opus, architect + pentester personas) | `kb/gates/validate-fix.json` — per-gate statuses only, never a verdict |
| 19 | verify | deterministic | `sec_overlay.verify` (no LLM) | applies the patch to a temp copy, re-scans, scores via `scoring.score_fix` |
| 20 | demote-noise | deterministic | `partition.demote_noise` (no LLM) | re-applies the noise-class→`informational` demotion over any later-arriving candidate |
| 21 | redteam | agent | `agents/redteam.md` (sonnet) → `agents/redteam-adversary.md` (opus); `sec_overlay.redteam` renders | `redteam-plan.md` |
| 22 | report | deterministic | `sec_overlay.report` (no LLM) | `report.sarif` + `report.md` |
| 23 | selfscore | deterministic | `sec_overlay.selfscore` (no LLM) | per-run finding-status counts into `state.json` `budget.self_score` |
| 24 | prove | agent, opt-in | `agents/prove.md` (opus); only when `scan_options.prove_findings` is true | `kb/prove.json` — the sole phase that may execute target-derived code, out-of-tree |
| 25 | artifact-gate | deterministic | `sec_overlay.artifact_gate` (no LLM) | `kb/gates/artifact-gate.json` — mechanical self-check the report/redteam-plan are internally consistent |
| 26 | artifact-review | agent | `agents/artifact-review.md` (opus, different family) | one verdict file — does the rendered report tell the truth; read-mostly, never deletes a receipt-backed finding |
| 27 | artifact-consistency | deterministic | `sec_overlay.artifact_consistency` (no LLM) | `kb/gates/artifact-consistency.json` — cross-references/claims reconcile across the finished run's own artifacts |
| 28 | postflight | deterministic | `sec_overlay.postflight` (no LLM) | durable `kb/prior_context.json`; dispatched automatically after artifact-review, the final phase |

See [running an audit](running-an-audit.md) for the exact commands, the quick deterministic
smoke-scan alternative (prefilter only, no agents), and the separate CI-oriented `review` mode.

## The phase-adversary gate and the architecture/threat-model gates

The false-positive ladder (§12-14 above) already battle-tests investigate findings. The
**earlier** analysis/context phases use two different deterministic-gate mechanisms, both
followed (per the `adversary_depth` knob below) by an independent LLM challenge:

- **recon and C1 context** use the general-purpose `phase_gate.py`: it builds claims as
  `{"id", "refs": [file or file:line, ...]}` via `claims_from_profile(profile)` /
  `claims_from_context(ctx)`, and `run_phase_checks(claims, <T>)` rejects a hard-unresolvable
  `file:line` reference with **no agent call at all**. It also flags a comment-only citation via
  `is_comment_line()` as a gate note (skipping prose files, since a Markdown heading would
  otherwise read as a comment).
- **architecture and threat_model** use `arch-gate`/`tm-gate` instead: `diagram_gate.py` checks
  every generated Mermaid diagram against node/participant/edge-label caps, a trust-boundary
  requirement for DFDs, and derivation provenance (a derived diagram must introduce no element
  absent from its stated source); `ste_lint.py` checks the accompanying prose against the
  checkable structural subset of ASD-STE100 (sentence length, semicolons, paragraph size).
  `tm-gate` additionally checks `threat-model.md` for duplication against `arc42.md`. Either
  gate halts the pipeline on a violation; the producer re-scopes (group → split → promote) and
  regenerates once.

In both cases, survivors may still go to `agents/phase-adversary.md` (opus, a different model
family, fresh context) under the `adversary_depth` knob below; its verdicts are recorded into
`kb/gates/<phase>.json` via `build_gate_record`/`write_gate_record`.

## `scan_options` knobs

Four knobs in `scan_options` let the orchestrator tune cost, coverage, and fan-out. Two carry
hard invariants that are **not** knobs:

- **`adversary_depth`** — `full` (default) runs the opus phase-adversary after every phase
  gate; `gate-by-exception` skips it when a phase adds no material new claims beyond context
  already adversarially validated. **Hard rule:** this only controls which phase-adversary
  invocations fire — it never lets a *finding* reach `confirmed` without a mechanical tool
  receipt. The finding-side FP ladder always runs at full strength regardless of this knob.
- **`model_tier_map`** — phase-to-model-tier overrides (default: sonnet for
  recon/architecture/threat-model/context-ingest/investigate/critic/redteam; opus for
  adversarial-validate/patch/phase-adversary/redteam-adversary/context-adversary). **Hard
  invariant — model-family diversity:** the adversarial validator must be a different, stronger
  model family than the sonnet producer. If an override would collapse finder and validator into
  the same family, the harness must detect it, fall back to a fresh-context validator, and log
  the degradation in `state.json` — never let the finder be the sole confirmer.
- **`wave_k` / `max_waves`** — override the investigate saturation parameters (`K=2` consecutive
  no-new-fingerprint waves = saturated; `max_waves=5` hard cap). Raising `wave_k` trades more
  investigate round-trips for recall; lowering `max_waves` tightens the token ceiling.
- **`token_budget`** — a soft per-scan output-token target that scales investigate fan-out
  width and gates whether the optional adaptive tuning loop (Phase 0.5) runs; it is a steering
  heuristic, not a hard abort, and a finding already in flight is never dropped mid-run.

## Multi-pass campaigns

The full pipeline above is one **pass**; a campaign repeats passes over one persistent
workspace. Each pass: `begin_pass(ws, sha)` pins the current SHA and increments `pass_number`
if the prior pass recorded stages; the phases run and each records completion; the pass ends
with `pass_report` (a state + findings-by-status summary).

On pass N>1 (incremental), the orchestrator scopes to changed code —
`diffscope.changed_files(<prior_sha>, "HEAD")` — and carries settled findings forward with a
drift re-check via `campaign.carry_forward`: settled findings (`confirmed`/`fixed`/`rejected`)
on **changed** files become `stale` and are re-examined; those on **unchanged** files are kept
as-is. The campaign never re-litigates a stable conclusion but always re-checks code that
moved. A full re-scan (pass-1 semantics every pass) remains the safe default; incremental
scoping is the token-saving optimization.

## Context ingestion and postflight (C1/C2)

The harness reads the repo's own security context and its own prior scans, while treating repo
docs strictly as **untrusted claims** — a doc never confirms a finding and never suppresses one,
it only produces leads to verify against code.

- **C1 context-ingest** runs after preflight, before recon, so its leads can feed recon's
  `attack_surface` (an attack-surface class may be added from a lead only if a code indicator
  also exists — docs never inflate scope alone). `agents/context-ingest.md` (sonnet, read-only)
  discovers context docs (`sec_overlay.context.discover_context_files` — `docs/`, `openspec/`,
  ADRs, `SECURITY*`, runbooks, `*-review*.md`, `test-findings*`) and the prior scan's
  `kb/prior_context.json`, trust-tagging every item (`untrusted-doc` / `prior-scan`). For each
  claimed control it sets `verify_status` (`PRESENT`/`MISSING`/`BYPASSABLE`) against code;
  MISSING/BYPASSABLE controls become `CTL-####` candidate findings (evidence
  `llm-claimed:doc-claim`, so a doc claim alone cannot confirm them). `agents/context-adversary.md`
  (opus) then pressure-checks that verification before any later phase consumes it.
- **C2 postflight** runs after report: `sec_overlay.postflight` distills settled results into
  the durable `kb/prior_context.json` (confirmed findings, rejected-with-rationale so they are
  not re-litigated, drift-keyed by SHA) for the *next* scan's C1 to read as higher-trust prior
  context (still drift-checked).

## Cross-repo correlation is a separate capability

Cross-repo correlation (`helpers/sec_overlay/correlate/`) is an optional, opt-in, multi-repo
capability that runs **after** N independent per-repo campaigns like the one above already
exist — it is not a numbered stage of this single-repo phase order. See
[cross-repo correlation](cross-repo-correlation.md) for its own workspace, edge model, and
producer/adversary pair.

## Related pages

- [Running an audit](running-an-audit.md) — the exact commands for each phase, the smoke-scan
  path, and environment prerequisites.
- [Agents](agents.md) — every prompt named above, its model tier, and the investigate gate
  ladder.
- [Helpers](helpers.md) — the deterministic modules that implement every non-agent step.
- [Cross-repo correlation](cross-repo-correlation.md) — the multi-repo capability noted above.
