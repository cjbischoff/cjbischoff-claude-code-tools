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

The mechanical driver (`sec_overlay.driver`/`run.py`) walks a 28-entry `PHASE_TABLE`
(`sec_overlay/phases.py`). Five more steps run alongside it but are not `PHASE_TABLE` rows
themselves — they are orchestrator-driven bootstrap/aid steps with no `record_stage` entry of
their own kind: **preflight**, **begin-pass**, **context-ingest** (paired with
context-adversary, C1), the **Tier-1 graph build** (T1), and **cluster** (runs between dedupe
and critic). `SKILL.md`'s generated phase table and its "BEGIN PHASE NOTES" region are the
canonical source this diagram and table are grounded in.

```mermaid
flowchart TD
    P0["preflight<br/>tools + CodeQL packs present?"] --> P1["begin_pass<br/>pin SHA"]
    P1 --> C1(("context-ingest to context-adversary (C1)<br/>repo docs as UNTRUSTED"))
    C1 --> T1["Tier-1 graph build<br/>structural substrate, LLM-free"]
    T1 --> RC["route-census<br/>source-derived route inventory, LLM-free"]
    RC --> RECON(("recon"))
    RECON --> RG["recall-gate<br/>unmentioned routes/catalog classes"]
    RG --> ARCH(("architecture")) --> AG["arch-gate<br/>diagram caps + STE"]
    AG --> TM(("threat_model")) --> TG["tm-gate<br/>+ duplication check"]
    TG --> PRE["prefilter<br/>semgrep+codeql+sca+secrets, never-silent"]
    PRE --> INV(("investigate<br/>parallel per class, loop-until-dry"))
    INV --> FG["findings-gate"] --> DED["dedupe<br/>refactor-resistant fingerprint"]
    DED --> CLUS["cluster<br/>3+ same-class/sink to systemic cluster"]
    CLUS --> LAD(("critic to judge to validate<br/>opus refutes"))
    LAD --> TR(("trace<br/>backward-trace reachability"))
    TR --> CAL["calibrate<br/>risk_score + CVSS v4.0"]
    CAL --> PAT(("patch")) --> VF(("validate-fix<br/>architect + pentester personas"))
    VF --> VER["verify<br/>apply patch to COPY, re-scan"]
    VER --> DN["demote-noise"]
    DN --> RT(("redteam to redteam-adversary"))
    RT --> REP["report<br/>report.sarif + report.md"]
    REP --> SS["selfscore"]
    SS --> PRV(("prove, opt-in<br/>only building/running out of tree"))
    PRV --> AGATE["artifact-gate<br/>deterministic self-check"]
    AGATE --> AREV(("artifact-review<br/>final opus adversary"))
    AREV --> AC["artifact-consistency<br/>terminal cross-artifact gate"]
    AC --> PF["postflight<br/>durable prior_context.json"]
```
*One audit pass. The five non-`PHASE_TABLE` steps (preflight, begin-pass, context-ingest/
context-adversary, Tier-1 graph, cluster) run alongside the table; everything else is a numbered
`PHASE_TABLE` row. Grounded in `sec_overlay/phases.py`'s `PHASE_TABLE` and `SKILL.md`'s generated
phase-table block and phase notes.*

| Step | Runs | Writes |
|---|---|---|
| Preflight (not table-driven) | `sec_overlay.preflight` | reports which SAST binaries + CodeQL query packs are installed |
| Begin pass (not table-driven) | `sec_overlay.state.begin_pass(ws, sha)` | pins the SHA, increments the pass counter |
| Context-ingest, C1 (not table-driven) | `agents/context-ingest.md` (sonnet) → `agents/context-adversary.md` (opus) | `kb/context.json` |
| Tier-1 graph (not table-driven) | `sec_overlay.graph build` (no LLM) | `kb/graph.json` v1 — structural index + regex call-edge heuristic + OSV/secrets/crypto facts |
| 1 `route-census` | `sec_overlay.route_census` (no LLM) | `kb/route-census.json`, a source-derived route inventory independent of recon's output |
| 2 `recon` | `agents/recon.md` (sonnet) | `kb/scan-profile.json` |
| 3 `recall-gate` | deterministic | records any census route/catalog class recon never named, into `kb/coverage-ledger.json` |
| 4 `architecture` | `agents/architecture.md` (sonnet) | `architecture/arc42.md` + diagrams |
| 5 `arch-gate` | `sec_overlay.diagram_gate` + `ste_lint` (no LLM) | `kb/gates/arch-gate.json` |
| 6 `threat_model` | `agents/threat-model.md` (sonnet) | `threat-model/threat-model.md` + `threat-model/dfd.mmd` |
| 7 `tm-gate` | same checks plus an arc42-duplication check | `kb/gates/tm-gate.json` |
| 8 `prefilter` | `sec_overlay.prefilter.run_prefilter` (no LLM) | candidate findings via semgrep+codeql+sca+secrets, run concurrently |
| 9 `investigate` | `agents/investigate.md` (sonnet, parallel per attack class) | `raw` / `rejected` findings; loops until saturated or capped |
| 10 `findings-gate` | `sec_overlay.findings_gate` (no LLM) | schema + tool-receipt validation |
| 11 `dedupe` | `sec_overlay.dedupe` (no LLM) | merges exact collisions, stamps refactor-resistant fingerprint |
| Cluster (not table-driven, runs here) | `sec_overlay.cluster` (no LLM) | groups ≥3 same-class/sink `raw` findings into one systemic cluster |
| 12-14 `critic` → `judge` → `validate` | `agents/critic.md` (sonnet) → `agents/judge.md` (cheap, tool-free) → `agents/validate.md` (opus, different family) | `confirmed` / `rejected` |
| 15 `trace` | `agents/trace.md` (opus) | backward-traces each confirmed sink; sets `reachability` |
| 16 `calibrate` | `sec_overlay.calibrate` (no LLM) | `risk_score` 1-10 from a real CVSS v4.0 vector |
| 17-18 `patch` → `validate-fix` | `agents/patch.md` (opus) → `agents/validate-fix.md` (opus, architect + pentester personas) | `patch_diff` on a throwaway copy; `kb/gates/validate-fix.json` |
| 19 `verify` | `sec_overlay.verify` (no LLM) | applies the patch to a temp copy, re-scans, sets `fixed`/`static-only`/`not-fixed` |
| 20 `demote-noise` | `sec_overlay.partition.demote_noise` (no LLM) | re-applies the noise-class demotion once more before red team |
| 21 `redteam` | `agents/redteam.md` (sonnet) → `agents/redteam-adversary.md` (opus); `sec_overlay.redteam` (no LLM) | `redteam-plan.md` |
| 22 `report` | `sec_overlay.report` (no LLM) | `report.sarif` + `report.md` |
| 23 `selfscore` | `sec_overlay.selfscore` (no LLM) | per-run finding-status counts persisted to `state.json` `budget.self_score` |
| 24 `prove` (opt-in) | `agents/prove.md` (opus), only when `scan_options.prove_findings` is true | `kb/prove.json`; the one phase that executes target-derived code, entirely out-of-tree under `ws.repro` |
| 25 `artifact-gate` | `sec_overlay.artifact_gate` (no LLM) | a cheap mechanical self-check that report/findings/red-team-plan are internally consistent |
| 26 `artifact-review` | `agents/artifact-review.md` (opus, different family) | the final adversary's judgment on whether the rendered report tells the truth; `kb/gates/artifact-review.json` |
| 27 `artifact-consistency` | `sec_overlay.artifact_consistency` (no LLM) | the terminal cross-artifact reconciliation gate |
| 28 `postflight` | `sec_overlay.postflight` | durable `kb/prior_context.json` |

See [running an audit](running-an-audit.md) for the exact commands and the quick deterministic
smoke-scan alternative (a one-shot prefilter + report run via `sec_overlay.cli scan`, no agents
and no other phase).

The `prove` phase is the one deliberate exception to "never execute the target" — and only
there: it may run target-derived code solely inside `ws.repro`, out of the target's own
working tree, and only promotes a finding when a real entry point was driven, the class has a
wrapper-decidable oracle, and the oracle observed the effect; anything weaker records a
degradation instead of promoting. See
[`docs/decisions/2026-08-31-prove-lane-execution.md`](/docs/decisions/2026-08-31-prove-lane-execution.md)
for the rejected alternatives and trade-offs behind confining execution to this one opt-in
phase.

## The phase-adversary gate

The false-positive ladder (`critic` → `judge` → `validate`, 12-14 above) already battle-tests
investigate findings. The
**earlier** analysis/context phases — recon, architecture, threat-model, and C1 context — each
end with a reusable phase gate so their output is trusted only after an independent challenge:

```
phase output -> deterministic pre-check (sec_overlay.phase_gate.run_phase_checks)
                  cited code ref does not resolve / malformed -> REJECT, no agent, log reason
                  resolves / can't-settle -> independent adversary (agents/phase-adversary.md,
                                             opus, DIFFERENT family, fresh context)
                only battle-tested claims flow forward -> kb/gates/<phase>.json
```

The deterministic pre-check builds claims as `{"id", "refs": [file or file:line, ...]}` — using
`sec_overlay.phase_gate.claims_from_profile(profile)` / `claims_from_context(ctx)` rather than
hand-rolled dicts — and runs `run_phase_checks(claims, <T>)`; a hard-unresolvable ref is
rejected with **no agent call at all**. `phase_gate.py` also flags a comment-only `file:line`
citation via `is_comment_line()` as a gate note (skipping prose files like `.md`/`.rst`/`.txt`,
since every Markdown heading would otherwise read as a comment) — a separate, additive check
from the basename-fallback note. Survivors go to `agents/phase-adversary.md` with
`{{PHASE}}` set to `recon`/`architecture`/`threat-model`/`context`; its INVALIDATED/WEAKENED
verdicts are applied back to the phase artifact and recorded with `build_gate_record` /
`write_gate_record` into `kb/gates/<phase>.json`. Same independence guard as `validate.md`:
opus, a different model family than the sonnet producer.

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

On pass N>1 (incremental), the `postflight` phase itself computes the drift set from the prior
context's pinned SHA — no caller passes a `changed_files` list by hand. Settled findings
carry forward with a drift re-check via `campaign.carry_forward`: settled findings
(`confirmed`/`fixed`/`rejected`) on **changed** files become `stale` and are re-examined; those
on **unchanged** files are kept as-is. The campaign never re-litigates a stable conclusion but
always re-checks code that moved. A full re-scan (pass-1 semantics every pass) remains the safe
default; incremental scoping is the token-saving optimization.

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
