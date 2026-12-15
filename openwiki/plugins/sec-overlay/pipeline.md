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

`SKILL.md`'s playbook is generated from the code's own `phases.PHASE_TABLE` (28 entries,
`<!-- BEGIN GENERATED: phase-table -->` markers rendered by `phase_docs.py`), plus steps that run
alongside the table but are not table entries themselves: preflight, begin-pass, C1
context-ingest/adversary, the Tier-1 graph build, the `cluster` pass (runs after `dedupe` but
before the critic/gate ladder), and the optional adaptive-tuning loop (legacy name "Phase 0.5",
between the analysis gates and prefilter). A renamed, reordered, or dropped `PHASE_TABLE` entry
is caught by `test_phase_docs.py` regenerating this same table from the code and diffing it
against every doc surface that embeds it — this page included only informally, since it isn't a
generated surface.

```mermaid
flowchart TD
    P0["0 preflight<br/>tools + CodeQL packs present?"] --> P1["1 begin-pass<br/>pin SHA"]
    P1 --> C1(("C1 context-ingest to context-adversary<br/>repo docs as UNTRUSTED"))
    C1 --> T1["T1 graph build<br/>Tier-1 substrate, LLM-free"]
    T1 --> RC["1 route-census<br/>code-derived route inventory"]
    RC --> RA(("2-7 recon to arch to threat_model<br/>each gated: recall-gate/arch-gate/tm-gate"))
    RA --> TUNE["tune-config, optional, legacy Phase 0.5<br/>ratcheted rule/exclusion loop, ≤3 rounds"]
    TUNE --> PRE["8 prefilter<br/>semgrep+codeql+sca+secrets, never-silent"]
    PRE --> INV(("9 investigate<br/>parallel per class, loop-until-dry"))
    INV --> FG1["10 findings-gate"]
    FG1 --> DED["11 dedupe<br/>refactor-resistant fingerprint"]
    DED --> CLUS["cluster, no-LLM<br/>3+ same-class/sink to systemic cluster"]
    CLUS --> LAD(("12-15 critic to judge to validate to trace<br/>opus refutes, different family"))
    LAD --> CAL["16 calibrate<br/>risk_score 1-10 + citations"]
    CAL --> PAT(("17-18 patch to validate-fix<br/>opus, two personas"))
    PAT --> VER["19 verify<br/>apply patch to COPY, re-scan"]
    VER --> DN["20 demote-noise"]
    DN --> RT(("21 redteam to redteam-adversary"))
    RT --> REP["22 report<br/>report.sarif + report.md"]
    REP --> SS["23 selfscore"]
    SS --> PRV["24 prove, opt-in, off by default<br/>the one execution exception"]
    PRV --> AG["25 artifact-gate"]
    AG --> AR(("26 artifact-review<br/>opus, different family"))
    AR --> AC["27 artifact-consistency"]
    AC --> PF["28 postflight<br/>durable prior_context.json"]
```
*One audit pass, deterministic Python steps as rectangles, agent-driven phases as rounded
nodes. Grounded in `SKILL.md`'s code-generated `PHASE_TABLE` and phase notes.*

| # | Phase | Kind | Runs | Writes / does |
|---|---|---|---|---|
| 0 | Preflight (not in `PHASE_TABLE`) | deterministic | `sec_overlay.preflight` | reports which SAST binaries + CodeQL query packs are installed |
| 1 | Begin pass (not in `PHASE_TABLE`) | deterministic | `sec_overlay.state.begin_pass(ws, sha)` | pins the SHA, increments the pass counter |
| C1 | Context-ingest (not in `PHASE_TABLE`) | agent | `agents/context-ingest.md` (sonnet) → `agents/context-adversary.md` (opus) | `kb/context.json` |
| T1 | Tier-1 substrate (not in `PHASE_TABLE`) | deterministic | `sec_overlay.graph build` | `kb/graph.json` v1 — structural index + regex call-edge heuristic + OSV/secrets/crypto facts |
| 1 | `route-census` | deterministic | `sec_overlay.route_census.census`, before recon | `kb/route-census.json` — code-derived route inventory, independent of recon's own output |
| 2 | `recon` | agent (sonnet) | `agents/recon.md` → phase-adversary gate | `kb/scan-profile.json` |
| 3 | `recall-gate` | deterministic | records unmentioned census routes/catalog classes right after recon | — |
| 4 | `architecture` | agent (sonnet) | `agents/architecture.md` → arch-gate | `architecture/` tree (C4 diagrams, `arc42.md`) |
| 5 | `arch-gate` | deterministic | `diagram_gate` + `ste_lint`, halts on cap/prose violation | gate verdict |
| 6 | `threat_model` | agent (sonnet) | `agents/threat-model.md` → tm-gate | `threat-model/` tree (DFD, STRIDE findings, hunt list) |
| 7 | `tm-gate` | deterministic | same checks as arch-gate plus a duplication check against `arc42.md` | gate verdict |
| — | `tune-config` (not in `PHASE_TABLE`, optional, legacy "Phase 0.5") | agent (sonnet) | `agents/tune-config.md`, ratcheted loop ≤3 rounds, ran only for a thorough audit | `kb/tuning/round_k/`; merges rules/exclusions into `sast_plan` only if `is_improvement` (lose-none + new-tool-receipt) |
| 8 | `prefilter` | deterministic | `sec_overlay.prefilter.run_prefilter` | candidate findings via semgrep+codeql+sca+secrets, run concurrently; never-silent backend accounting |
| 9 | `investigate` | agent (sonnet, parallel per class) | `agents/investigate.md` | `raw` / `rejected` findings |
| 10 | `findings-gate` | deterministic | `sec_overlay.findings_gate` | schema + tool-receipt validation, right after investigate |
| 11 | `dedupe` | deterministic | `sec_overlay.dedupe` | merges exact collisions, stamps refactor-resistant fingerprint |
| — | `cluster` (not in `PHASE_TABLE`, runs here) | deterministic | `sec_overlay.cluster` | groups ≥3 same-class/sink `raw` findings into one systemic cluster, before critic |
| 12 | `critic` | agent (sonnet) | `agents/critic.md` | rejects non-shipping/production-unreachable code |
| 13 | `judge` | agent (cheap, tool-free) | `agents/judge.md` | `judge_verdict`: uphold/severity-inflated/downgrade — never hard-rejects |
| 14 | `validate` | agent (opus, different family) | `agents/validate.md` | `confirmed` / `rejected` |
| 15 | `trace` | agent (opus) | `agents/trace.md`, before red team | `reachability` verdict (`{reachable, blocker, chain}`); demotes provably-unreachable findings |
| 16 | `calibrate` | deterministic | `sec_overlay.calibrate` | `risk_score` 1-10; promotes `runtime_dependent` raw findings to `needs-deployment-testing` |
| 17 | `patch` | agent (opus) | `agents/patch.md` | `patch_diff` on confirmed findings |
| 18 | `validate-fix` | agent (opus, two personas) | `agents/validate-fix.md` | `kb/gates/validate-fix.json` (per-gate statuses; `verify.apply_fix_gates` scores them, never the agent) |
| 19 | `verify` | deterministic | `sec_overlay.verify` | applies the patch to a temp copy, re-scans, sets `fixed`/`static-only`/`not-fixed` |
| 20 | `demote-noise` | deterministic | `partition.demote_noise`, re-applied | demotes any finding that reached candidate status later in the pipeline, before red team |
| 21 | `redteam` | agent (sonnet) → adversary (opus) | `agents/redteam.md` → `agents/redteam-adversary.md`; `sec_overlay.redteam` | `redteam-plan.md` |
| 22 | `report` | deterministic | `sec_overlay.report` | `report.sarif` + `report.md`; auto-builds `kb/coverage-ledger.json` when absent |
| 23 | `selfscore` | deterministic | `sec_overlay.selfscore` | per-run finding-status counts written to `state.json`, matching the gated `findings` exactly |
| 24 | `prove` (opt-in, off by default) | agent (opus) | `agents/prove.md` → `sec_overlay.prove` | `kb/prove.json`; the one phase allowed to execute target-derived code — see [running an audit](running-an-audit.md#the-prove-lane--the-one-documented-exception) |
| 25 | `artifact-gate` | deterministic | `sec_overlay.artifact_gate` | mechanical self-check: report/detail-file/red-team-plan consistency; never judges exploitability |
| 26 | `artifact-review` | agent (opus, different family) | `agents/artifact-review.md` | final adversary judgment on whether the rendered report tells the truth; read-mostly |
| 27 | `artifact-consistency` | deterministic | terminal cross-artifact consistency gate | reconciles cross-references, next-actions, coverage claims, self-score vs. report |
| 28 | `postflight` | deterministic | `sec_overlay.postflight` | durable `kb/prior_context.json` for the next scan's C1 |

See [running an audit](running-an-audit.md) for the exact commands and the quick deterministic
smoke-scan alternative (preflight/prefilter/report only, no agents).

## The phase-adversary gate

The false-positive ladder (critic → judge → validate, phases 12-14 above) already battle-tests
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
- **C2 postflight** is `PHASE_TABLE`'s last phase (28, `postflight`), dispatched automatically
  after `artifact-review`/`artifact-consistency`: `sec_overlay.postflight` distills settled
  results into the durable `kb/prior_context.json` (confirmed findings, rejected-with-rationale
  so they are not re-litigated, drift-keyed by SHA) for the *next* scan's C1 to read as
  higher-trust prior context (still drift-checked).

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
