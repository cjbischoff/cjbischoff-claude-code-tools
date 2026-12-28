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
A separate, lighter diff-scoped track exists for pull-request review — see
[diff-scoped review mode](review-mode.md) — which runs none of the phases below.

## The full phase order

`SKILL.md`'s `PHASE_TABLE` is machine-generated (a marker-delimited block `phase_docs.py`
regenerates from code, so the table below cannot drift from what `driver.py` actually runs) and
currently lists 28 phases, numbered in run order. Five more steps (preflight, begin-pass,
context-ingest/-adversary, the Tier-1 graph build, and the 7.5 cluster pass) run alongside this
table but are not `PHASE_TABLE` entries themselves.

```mermaid
flowchart TD
    P0["Preflight<br/>tools + CodeQL packs present?"] --> P1["Begin pass<br/>pin SHA"]
    P1 --> C1(("Context-ingest to context-adversary<br/>repo docs as UNTRUSTED"))
    C1 --> T1["Tier-1 substrate build<br/>LLM-free"]
    T1 --> RC["1 route-census<br/>deterministic, from source"]
    RC --> RE(("2 recon")) --> RG["3 recall-gate"]
    RG --> AR(("4 architecture")) --> AG["5 arch-gate"]
    AG --> TM(("6 threat_model")) --> TG["7 tm-gate"]
    TG --> PRE["8 prefilter<br/>semgrep+codeql+sca+secrets"]
    PRE --> INV(("9 investigate<br/>parallel per class, loop-until-dry"))
    INV --> FG["10 findings-gate"]
    FG --> DED["11 dedupe"]
    DED --> CLUS["cluster, no LLM<br/>3+ same-class/sink"]
    CLUS --> CR(("12-14 critic to judge to validate"))
    CR --> TR(("15 trace, opus<br/>reachability"))
    TR --> CAL["16 calibrate"]
    CAL --> PAT(("17-18 patch to validate-fix"))
    PAT --> VER["19 verify"]
    VER --> DN["20 demote-noise"]
    DN --> RT(("21 redteam to redteam-adversary"))
    RT --> REP["22 report"]
    REP --> SS["23 selfscore"]
    SS --> PR(("24 prove, opus, opt-in"))
    PR --> AGT["25 artifact-gate"]
    AGT --> ARV(("26 artifact-review, opus"))
    ARV --> AC["27 artifact-consistency"]
    AC --> POST["28 postflight<br/>durable prior_context.json"]
```
*One audit pass, deterministic steps as rectangles, agent-driven phases as rounded nodes.
Grounded in `SKILL.md`'s generated `PHASE_TABLE` and phase notes.*

| # | Phase | Kind | Prompt / module |
|---|---|---|---|
| 1 | `route-census` | deterministic | `sec_overlay.route_census` — writes `kb/route-census.json` from source, independent of recon's own claims |
| 2 | `recon` | agent | `agents/recon.md` (sonnet) → `kb/scan-profile.json` |
| 3 | `recall-gate` | deterministic | recomputes the census + dependency-catalog checks and records any gap into `kb/coverage-ledger.json`, demoting `completeness` to `partial` |
| 4 | `architecture` | agent | `agents/architecture.md` (sonnet) → `architecture/` (C4 diagrams + `arc42.md`) |
| 5 | `arch-gate` | deterministic | `sec_overlay.diagram_gate` + `ste_lint`; halts on a diagram-cap or prose violation |
| 6 | `threat_model` | agent | `agents/threat-model.md` (sonnet) → `threat-model/` (`dfd.mmd`, attack sequences, STRIDE table) |
| 7 | `tm-gate` | deterministic | same checks as `arch-gate` plus a duplication check against `arc42.md` |
| 8 | `prefilter` | deterministic | `sec_overlay.prefilter.run_prefilter` — semgrep+codeql+sca+secrets, concurrent, never-silent |
| 9 | `investigate` | agent | `agents/investigate.md` (sonnet, parallel per attack class) → `raw`/`rejected` |
| 10 | `findings-gate` | deterministic | `sec_overlay.findings_gate` — schema validity, right after investigate |
| 11 | `dedupe` | deterministic | `sec_overlay.dedupe` — merges exact collisions, stamps a refactor-resistant fingerprint |
| 12 | `critic` | agent | `agents/critic.md` (sonnet) — production-viability filter |
| 13 | `judge` | agent | `agents/judge.md` (cheap, no tools) — severity-inflation check |
| 14 | `validate` | agent | `agents/validate.md` (opus, different family) → `confirmed`/`rejected` |
| 15 | `trace` | agent | `agents/trace.md` (opus) — reachability verdict + blocker taxonomy |
| 16 | `calibrate` | deterministic | `sec_overlay.calibrate` → `risk_score` 1-10 |
| 17 | `patch` | agent | `agents/patch.md` (opus) → `patch_diff` on a throwaway copy |
| 18 | `validate-fix` | agent | `agents/validate-fix.md` (opus, architect + pentester personas) → `kb/gates/validate-fix.json` |
| 19 | `verify` | deterministic | `sec_overlay.verify` — applies the patch to a temp copy, re-scans, scores via `scoring.score_fix` |
| 20 | `demote-noise` | deterministic | re-applies the noise-class→`informational` demotion over anything that reached candidate status later |
| 21 | `redteam` | agent | `agents/redteam.md` (sonnet) → `agents/redteam-adversary.md` (opus); `sec_overlay.redteam` renders `redteam-plan.md` |
| 22 | `report` | deterministic | `sec_overlay.report` → `report.sarif` + `report.md` |
| 23 | `selfscore` | deterministic | `sec_overlay.selfscore` — per-run finding-status counts |
| 24 | `prove` | agent | `agents/prove.md` (opus, **opt-in**) — the one phase that executes target-derived code |
| 25 | `artifact-gate` | deterministic | `sec_overlay.artifact_gate` — deterministic self-check on the rendered report |
| 26 | `artifact-review` | agent | `agents/artifact-review.md` (opus, different family) — final adversary on the rendered output |
| 27 | `artifact-consistency` | deterministic | terminal cross-artifact reconciliation; never judges a finding |
| 28 | `postflight` | deterministic | `sec_overlay.postflight` → durable `kb/prior_context.json` |

See [running an audit](running-an-audit.md) for the exact commands and the quick deterministic
smoke-scan alternative (prefilter + report only, no agents).

### Notable phases beyond the earlier walkthrough

- **`route-census`** inventories routes/entry points **from source**, independent of what recon
  claims — an unnamed route still appears as a gap even if no agent ever mentions it.
  `recall-gate` right after recon closes the loop deterministically; a separate
  `agents/recall-adversary.md` (opus) judges omissions recon's claims-based phase-adversary gate
<!-- openwiki: broken internal link [agents.md#phase-2--recon--architecture--threat-model] heading anchor "phase-2--recon--architecture--threat-model" does not exist in "agents.md". Fix the href or restore the target, then delete this comment. -->
  cannot see (see [agents](agents.md#phase-2--recon--architecture--threat-model)).
- **`demote-noise`** is a second pass of the same noise-class demotion `prefilter` already runs
  once, re-applied before red team sees the finding set — catching anything that reached
  candidate status later in the pipeline (e.g. via `prove`'s own findings).
- **`prove`** is opt-in (`scan_options.prove_findings`, absent/false by default) and is the
  **only** phase permitted to execute target-derived code, and only out-of-tree under
  `ws.repro` — the target's own working tree is never touched. See `docs/decisions/2026-08-31-prove-lane-execution.md`
  for the three conditions a proof must satisfy before it promotes a finding, and the rejected
  alternatives (no sandbox on darwin; a null `receipt_tier` on a reproduction-only confirmation).
- **`artifact-gate` → `artifact-review` → `artifact-consistency`** is a three-layer terminal
  check on the *rendered output itself*, distinct from the finding-level FP ladder: a
  deterministic self-check (no leftover placeholder, every finding has a detail file and a
  red-team directive), an opus adversary judging whether the report tells the truth about what
  the run found (claim-to-evidence, impact honesty, red-team coverage), then a deterministic
  reconciliation that every cross-reference resolves and the self-score doesn't contradict the
  report. None of the three can delete a receipt-backed finding — only demote severity or flag an
  open question, same safety contract as everywhere else.

## The phase-adversary gate

The false-positive ladder (§8-9 above) already battle-tests investigate findings. The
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

**Recon gets one extra adversary pass the other two phases don't:** after `phase-adversary.md`
runs on recon, `agents/recall-adversary.md` (opus, fresh context) reads
`sec_overlay.phase_gate.recall_claims(ws, profile, target_root=<T>)` plus `kb/route-census.json`
and judges what recon **left out** — a framework the census table misses, an attack class the
code implies with no matching indicator, or a route registered a second way. Because
`phase-adversary.md`'s verdict tables are count-invariant (one verdict per input claim) and a
recall row has no matching input claim by construction, this has to be a separate agent rather
than folded into the first. Its own deterministic `recall-gate` phase (table above) records any
gap it independently computes into `kb/coverage-ledger.json`, demoting `completeness` to
`partial` — but an *adversary-only* `OMISSION` row the deterministic check didn't also catch has
no automatic route into the ledger; a reviewer records that by hand as follow-up work.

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
- [Diff-scoped review mode](review-mode.md) — the separate, lighter `cli review` track for
  pull-request review instead of a full audit pass.
- [Agents](agents.md) — every prompt named above, its model tier, and the investigate gate
  ladder.
- [Helpers](helpers.md) — the deterministic modules that implement every non-agent step.
- [Cross-repo correlation](cross-repo-correlation.md) — the multi-repo capability noted above.
