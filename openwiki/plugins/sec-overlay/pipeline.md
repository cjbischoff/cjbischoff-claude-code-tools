---
type: architecture-overview
title: sec-overlay Audit Pipeline
description: The full phase order of a sec-overlay audit pass (28 PHASE_TABLE entries plus five non-table steps), the phase-adversary gate mechanism, the terminal artifact-consistency chain, the tuning knobs, and the multi-pass campaign model.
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

`SKILL.md`'s phase table is **generated, not hand-maintained** — `sec_overlay.phase_docs`
renders it from `phases.PHASE_TABLE` into every document that states it (`SKILL.md`, the skill
root `README.md`, `agents/README.md`, `helpers/README.md`). `python -m sec_overlay.phase_docs
--check` fails on a document that has drifted from the table; `--write` regenerates one in
place. `python -m sec_overlay.cli audit` also exists as a **deterministic phase-driver** —
`helpers/sec_overlay/driver.py` walks `PHASE_TABLE`, runs each deterministic phase's action
directly, and for an agent phase prints the exact dispatch and halts until the orchestrator
(the main agent) supplies that phase's declared outputs. It never calls a model itself; agent
phases stay external and independent either way.

## The full phase order

Five steps run alongside `PHASE_TABLE` but are not table entries themselves (preflight, begin
pass, context-ingest, the Tier-1 graph build, and clustering); every other step below is one of
the 28 `PHASE_TABLE` entries, in table order:

```mermaid
flowchart TD
    P0["Preflight<br/>tools + CodeQL packs present?"] --> P1["Begin pass<br/>pin SHA"]
    P1 --> C1(("Context-ingest to context-adversary<br/>repo docs as UNTRUSTED"))
    C1 --> T1["Tier-1 substrate<br/>graph build, LLM-free"]
    T1 --> RC["1 route-census<br/>code-derived route inventory"]
    RC --> RE(("2 recon"))
    RE --> RG["3 recall-gate<br/>census+catalog gaps into coverage ledger"]
    RG --> AR(("4 architecture"))
    AR --> AG["5 arch-gate"]
    AG --> TM(("6 threat_model"))
    TM --> TG["7 tm-gate"]
    TG --> PRE["8 prefilter<br/>semgrep+codeql+sca+secrets, never-silent"]
    PRE --> INV(("9 investigate<br/>parallel per class, loop-until-dry"))
    INV --> FG["10 findings-gate"]
    FG --> DED["11 dedupe"]
    DED --> CLUS["7.5 cluster<br/>3+ same-class/sink to systemic cluster"]
    CLUS --> LAD(("12-14 critic to judge to validate, opus refutes"))
    LAD --> TR(("15 trace<br/>backward sink-to-entry reachability"))
    TR --> CAL["16 calibrate<br/>risk_score 1-10"]
    CAL --> PAT(("17-18 patch to validate-fix"))
    PAT --> VER["19 verify<br/>apply patch to COPY, re-scan"]
    VER --> DN["20 demote-noise"]
    DN --> RT(("21 redteam to redteam-adversary"))
    RT --> REP["22 report<br/>report.sarif + report.md"]
    REP --> SS["23 selfscore"]
    SS --> PRV(("24 prove, opt-in<br/>only out-of-tree reproduction"))
    PRV --> AGATE["25 artifact-gate<br/>self-check: no stale/placeholder content"]
    AGATE --> AREV(("26 artifact-review, opus adversary"))
    AREV --> ACON["27 artifact-consistency<br/>cross-artifact reconciliation"]
    ACON --> POST["28 postflight<br/>durable prior_context.json"]
```
*One audit pass, deterministic Python steps as rectangles, agent-driven phases as rounded
nodes. Grounded in `SKILL.md`'s generated `PHASE_TABLE` and its per-phase operator notes.*

| # | Phase | Runs | Writes |
|---|---|---|---|
| — | Preflight | `sec_overlay.preflight` | reports which SAST binaries + CodeQL query packs are installed |
| — | Begin pass | `sec_overlay.state.begin_pass(ws, sha)` | pins the SHA, increments the pass counter |
| — (C1) | Context-ingest | `agents/context-ingest.md` (sonnet) → `agents/context-adversary.md` (opus) | `kb/context.json` |
| — (T1) | Tier-1 substrate | `sec_overlay.graph build` (no LLM) | `kb/graph.json` v1 — structural index + regex call-edge heuristic + OSV/secrets/crypto facts |
| 1 | route-census | `sec_overlay.route_census.census` (no LLM) | `kb/route-census.json` — code-derived route inventory (OpenAPI-first, framework regex fallback), independent of recon's own output |
| 2 | recon | `agents/recon.md` (sonnet) → `agents/phase-adversary.md` (opus) | `kb/scan-profile.json` |
| 3 | recall-gate | driver phase `_act_recall_gate` (no LLM) | records unmentioned census routes/catalog classes into `kb/coverage-ledger.json`, demoting `completeness` to `partial` |
| 4 | architecture | `agents/architecture.md` (sonnet) → `agents/phase-adversary.md` (opus) | `architecture/` tree (C4 diagrams, runtime-view sequences, `arc42.md`) |
| 5 | arch-gate | `sec_overlay.diagram_gate` + `ste_lint` (no LLM) | halts on a diagram-cap or prose violation |
| 6 | threat_model | `agents/threat-model.md` (sonnet) → `agents/phase-adversary.md` (opus) | `threat-model/` tree (`dfd.mmd`, `attack-sequences/`, `threat-model.md`) |
| 7 | tm-gate | same checks as arch-gate plus a duplication check against `arc42.md` | halts on the same violations |
| 8 | prefilter | `sec_overlay.prefilter.run_prefilter` (no LLM) | candidate findings via semgrep+codeql+sca+secrets, run concurrently; never-silent backend accounting |
| 9 | investigate | `agents/investigate.md` (sonnet, parallel per attack class) | `raw` / `rejected` findings; loops until saturated or capped |
| 10 | findings-gate | `sec_overlay.findings_gate` (no LLM) | schema + tool-receipt validation of every finding record |
| 11 | dedupe | `sec_overlay.dedupe` (no LLM) | merges exact collisions, stamps refactor-resistant fingerprint |
| — (7.5) | cluster | `sec_overlay.cluster` (no LLM) | groups ≥3 same-class/sink `raw` findings into one systemic cluster |
| 12-14 | critic → judge → validate | `agents/critic.md` (sonnet) → `agents/judge.md` (cheap, tool-free) → `agents/validate.md` (opus, different family) | `confirmed` / `rejected` |
| 15 | trace | `agents/trace.md` (opus) | backward-traces each confirmed sink to an entry point; sets `reachability` (`{reachable, blocker, chain}`) |
| 16 | calibrate | `sec_overlay.calibrate` (no LLM) | `risk_score` 1-10; promotes `runtime_dependent` raw findings to `needs-deployment-testing` |
| 17-18 | patch → validate-fix | `agents/patch.md` (opus) → `agents/validate-fix.md` (opus, architect + pentester personas) | `patch_diff` on a throwaway copy; `kb/gates/validate-fix.json` (per-gate statuses, never a verdict) |
| 19 | verify | `sec_overlay.verify` (no LLM) | applies the patch to a temp copy, re-scans, sets `fixed` / `static-only` / `not-fixed` |
| 20 | demote-noise | `sec_overlay.partition.demote_noise` (no LLM) | re-applies the prefilter's noise-class demotion to any candidate promoted later in the pipeline, before red team |
| 21 | redteam | `agents/redteam.md` (sonnet) → `agents/redteam-adversary.md` (opus); `sec_overlay.redteam` (no LLM) | `redteam-plan.md` |
| 22 | report | `sec_overlay.report` (no LLM) | `report.sarif` + `report.md` (confirmed/fixed + needs-deployment-testing) |
| 23 | selfscore | `sec_overlay.selfscore` (no LLM) | per-run finding-status counts persisted to `state.json` `budget.self_score` |
| 24 | prove | `agents/prove.md` (opus, **opt-in**) | out-of-tree reproduction (`ws.repro`); promotes a finding to `confirmed` only when a real entrypoint drove a wrapper-decidable oracle |
| 25 | artifact-gate | `sec_overlay.artifact_gate` (no LLM) | self-check that the rendered report/findings/red-team plan are internally consistent — no leftover placeholder, every shipping finding has a detail file and a directive |
| 26 | artifact-review | `agents/artifact-review.md` (opus, different family) | final adversary judgment on whether the report tells the truth; read-mostly, can demote but never delete a receipt-backed finding |
| 27 | artifact-consistency | `sec_overlay.artifact_consistency` (no LLM) | terminal cross-reference reconciliation — every triage id resolves, coverage claim matches the ledger, self-score doesn't contradict the report |
| 28 | postflight | `sec_overlay.postflight` | durable `kb/prior_context.json` — confirmed findings, rejected-with-rationale, drift-keyed by SHA |

See [running an audit](running-an-audit.md) for the exact commands and the quick deterministic
smoke-scan alternative (preflight + prefilter + report only, no agents).

## New in this phase order: route-census, recall-gate, trace, and the terminal gate chain

Four phases are worth calling out because they did not exist in earlier versions of this
pipeline and change what "coverage" and "a finished run" mean:

- **`route-census`** runs *before* recon and reads route registrations straight from source
  (`sec_overlay.route_census`, OpenAPI-first with a framework-regex fallback) — independent of
  what recon itself reports, so an unnamed route still shows up as a gap even if recon's own
  analysis missed it.
- **`recall-gate`** runs immediately after recon and recomputes the same census plus the
  dependency-sink catalog, writing any gap into `kb/coverage-ledger.json` via
  `route_control.record_route_gaps`. This demotes `completeness` to `partial` automatically — a
  deterministic omission can never be silently reported as a complete audit. An
  *adversary-only* omission (one the recall adversary alone catches, see
  [agents — the pipeline, as prompts](agents.md#the-pipeline-as-prompts)) has no automatic
  ledger route; a reviewer must record it by hand.
- **`trace`** runs after `validate`, before `calibrate`: it backward-traces each confirmed
  sink to an entry point and sets the `reachability` verdict
  (`{reachable, blocker, chain}`) that the red-team phase reads as its primary
  static-settled-vs-needs-runtime discriminator.
- **`artifact-gate` → `artifact-review` → `artifact-consistency`** is a three-step terminal
  chain that runs *after* `prove`/`selfscore` and *before* `postflight`: a deterministic
  self-check, then an opus adversary's judgment on whether the report tells the truth, then a
  deterministic cross-reference reconciliation across the finished run's own artifacts. None of
  the three judges exploitability or deletes a finding — that stays the earlier ladder's job —
  but together they catch a stale, overclaiming, or internally contradictory report before a
  human reads it.

## The phase-adversary gate

The false-positive ladder (§12-14 above) already battle-tests investigate findings. The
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

For the recon phase only, one extra adversary runs after the phase-adversary gate:
`agents/recall-adversary.md` (opus, fresh context), reading `phase_gate.recall_claims` plus
`kb/route-census.json` — see [recall-gate above](#new-in-this-phase-order-route-census-recall-gate-trace-and-the-terminal-gate-chain).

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
- **`scan_options.prove_findings`** — off by default. When `true`, the `prove` phase (#24 above)
  runs and may execute target-derived code out of tree under `ws.repro`; this is the harness's
  one and only opt-in exception to never executing the target. See
  [`docs/decisions/2026-08-31-prove-lane-execution.md`](/docs/decisions/2026-08-31-prove-lane-execution.md)
  for the design decision and its stated trade-offs.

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
- **C2 postflight** (phase #28 above) runs last: `sec_overlay.postflight` distills settled
  results into the durable `kb/prior_context.json` (confirmed findings, rejected-with-rationale
  so they are not re-litigated, drift-keyed by SHA) for the *next* scan's C1 to read as
  higher-trust prior context (still drift-checked).

## A separate audit mode: diff-scoped review

Everything above is the full, multi-phase audit pass. `sec_overlay.cli review` is a different,
lighter-weight mode — not a `PHASE_TABLE` entry — that reviews only a diff (a branch, a single
commit, or uncommitted changes) rather than a whole repository. See
[running an audit](running-an-audit.md#diff-scoped-review-review) for what it does and when to
reach for it instead of a full pass.

## Cross-repo correlation is a separate capability

Cross-repo correlation (`helpers/sec_overlay/correlate/`) is an optional, opt-in, multi-repo
capability that runs **after** N independent per-repo campaigns like the one above already
exist — it is not a stage of this single-repo phase order. See
[cross-repo correlation](cross-repo-correlation.md) for its own workspace, edge model, and
producer/adversary pair.

## Related pages

- [Running an audit](running-an-audit.md) — the exact commands for each phase, the smoke-scan
  path, the diff-scoped `review` mode, and environment prerequisites.
- [Agents](agents.md) — every prompt named above, its model tier, and the investigate gate
  ladder.
- [Helpers](helpers.md) — the deterministic modules that implement every non-agent step.
- [Cross-repo correlation](cross-repo-correlation.md) — the multi-repo capability noted above.
