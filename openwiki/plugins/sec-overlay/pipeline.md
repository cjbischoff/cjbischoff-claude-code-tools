---
type: architecture-overview
title: sec-overlay Audit Pipeline
description: The full 28-phase order of a sec-overlay audit pass, generated from a single code table (sec_overlay.phases.PHASE_TABLE), the phase-adversary gate mechanism, the tuning knobs, and the multi-pass campaign model.
tags: [sec-overlay, pipeline, phases, phase-adversary, multi-pass]
openwiki:
  roles: [architecture, workflow]
  change_kinds: [lifecycle, phase-ordering]
  source_paths: [plugins/sec-overlay/skills/sec-overlay/helpers/sec_overlay/phases.py, plugins/sec-overlay/skills/sec-overlay/helpers/sec_overlay/driver.py, plugins/sec-overlay/skills/sec-overlay/helpers/sec_overlay/phase_docs.py, plugins/sec-overlay/skills/sec-overlay/SKILL.md]
  symbols: [PHASE_TABLE, PhaseSpec, next_actionable_phase, drive]
  test_paths: [plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_phases.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_driver.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_phase_docs.py, plugins/sec-overlay/skills/sec-overlay/helpers/tests/test_phase_artifact_contract.py]
  validation_commands: ["uv run python -m sec_overlay.phase_docs --check", "uv run pytest tests/test_phases.py tests/test_phase_docs.py tests/test_driver.py -q"]
  invariants: ["A phase is done only when all its outputs exist AND record_stage ran.", "PHASE_TABLE is the single source of truth; SKILL.md, the skill README.md, agents/README.md, and helpers/README.md are all generated from it."]
---

# sec-overlay audit pipeline

One audit pass runs a fixed phase order, driven by the main agent following
[`SKILL.md`](/plugins/sec-overlay/skills/sec-overlay/SKILL.md) (the full playbook; this page is
the map). The phase order itself is **not hand-maintained prose** — it is generated from one
code table, `sec_overlay.phases.PHASE_TABLE` (28 `PhaseSpec` entries), by
`helpers/sec_overlay/phase_docs.py` into four documents: `SKILL.md`, the skill's own
`README.md`, `agents/README.md`, and `helpers/README.md`. Deterministic phases run
`uv run python -m sec_overlay.<module>` from `skills/sec-overlay/helpers/`; agent phases spawn a
subagent with the named `agents/*.md` prompt, substituting tokens like
`{{TARGET}}`/`{{WORKSPACE}}`/`{{ATTACK_CLASS}}`. Every phase is recorded with
`record_stage(<WS>, "<phase>")` so an interrupted run can resume — a phase is only "done" when
all its outputs exist **and** `record_stage` ran, never inferred from one file's presence
(`driver.next_actionable_phase` is what the resumer actually calls).

## The full phase order

Five steps run alongside `PHASE_TABLE` but are not table entries themselves (no generated
operator note, no `phase_docs` regeneration dependency): **Preflight** (tool/pack check),
**Begin pass** (`state.begin_pass` pins the SHA), **C1 context-ingest → context-adversary**
(repo docs as untrusted claims, before recon so its leads can feed `attack_surface`), **T1
graph build** (the LLM-free Tier-1 structural/call-edge substrate), and **cluster** (groups
≥3 same-class/same-sink `raw` findings into one systemic cluster, between `dedupe` and the
false-positive ladder).

```mermaid
flowchart TD
    P0["Preflight<br/>tools + CodeQL packs present?"] --> P1["Begin pass<br/>pin SHA"]
    P1 --> C1(("C1 context-ingest to context-adversary<br/>repo docs as UNTRUSTED"))
    C1 --> T1["T1 graph build<br/>Tier-1 substrate, LLM-free"]
    T1 --> RC["1 route-census<br/>code-derived route inventory"]
    RC --> RA(("2 recon to 3 recall-gate<br/>(no LLM) demoted census/catalog omissions"))
    RA --> ARCH(("4 architecture to 5 arch-gate"))
    ARCH --> TM(("6 threat_model to 7 tm-gate"))
    TM --> PRE["8 prefilter<br/>semgrep+codeql+sca+secrets, never-silent"]
    PRE --> INV(("9 investigate<br/>parallel per class, loop-until-dry"))
    INV --> GATE1["10 findings-gate"]
    GATE1 --> DED["11 dedupe<br/>refactor-resistant fingerprint"]
    DED --> CLUS["cluster<br/>3+ same-class/sink to systemic cluster"]
    CLUS --> LAD(("12-14 critic to judge to validate, opus refutes"))
    LAD --> TRC(("15 trace<br/>reachability + blocker taxonomy"))
    TRC --> CAL["16 calibrate<br/>risk_score 1-10"]
    CAL --> PAT(("17 patch to 18 validate-fix"))
    PAT --> VER["19 verify<br/>apply patch to COPY, re-scan"]
    VER --> DN["20 demote-noise"]
    DN --> RT(("21 redteam to redteam-adversary"))
    RT --> REP["22 report<br/>report.sarif + report.md"]
    REP --> SS["23 selfscore"]
    SS --> PRV(("24 prove<br/>opt-in, proof-by-execution"))
    PRV --> AG["25 artifact-gate"]
    AG --> AR(("26 artifact-review"))
    AR --> AC["27 artifact-consistency"]
    AC --> POST["28 postflight<br/>durable prior_context.json"]
```
*One audit pass, deterministic Python steps as rectangles, agent-driven phases as rounded
nodes. Grounded in `sec_overlay.phases.PHASE_TABLE` and `SKILL.md`'s generated phase table and
operator notes.*

| # | Phase | Kind | Runs / prompt | Note |
|---|---|---|---|---|
| 1 | `route-census` | deterministic | `sec_overlay.route_census.census` | Code-derived route inventory, independent of recon — an unnamed route is a gap even if recon never saw it. |
| 2 | `recon` | agent | `agents/recon.md` (sonnet) → phase-gated | Writes `kb/scan-profile.json`. |
| 3 | `recall-gate` | deterministic | `route_control.record_route_gaps` | Runs right after recon; records census/catalog routes recon's plan omitted into `kb/coverage-ledger.json`, demoting `completeness` to `partial`. |
| 4 | `architecture` | agent | `agents/architecture.md` (sonnet) → gated | C4 diagrams + `arc42.md`. |
| 5 | `arch-gate` | deterministic | `diagram_gate` + `ste_lint` | Halts on a cap/prose violation. |
| 6 | `threat_model` | agent | `agents/threat-model.md` (sonnet) → gated | `dfd.mmd`, attack sequences, STRIDE findings. |
| 7 | `tm-gate` | deterministic | same checks + a duplication check vs `arc42.md` | — |
| 8 | `prefilter` | deterministic | `run_prefilter` | Runs semgrep/codeql/sca/secrets concurrently; never-silent backend accounting. |
| 9 | `investigate` | agent | `agents/investigate.md` (sonnet, parallel per class) | Loops until saturated or capped. |
| 10 | `findings-gate` | deterministic | `findings_gate.validate_findings` | Runs right after investigate now, before dedupe — not at the end of the ladder. |
| 11 | `dedupe` | deterministic | `sec_overlay.dedupe` | — |
| 12-14 | `critic` → `judge` → `validate` | agent | sonnet → cheap/tool-free → opus | False-positive ladder; `confirmed`/`rejected`. |
| 15 | `trace` | agent | `agents/trace.md` (opus) | Backward-traces sink→entry; writes `reachability` (the static-settled vs needs-runtime discriminator for red team). |
| 16 | `calibrate` | deterministic | `sec_overlay.calibrate` | `risk_score` 1-10. |
| 17-18 | `patch` → `validate-fix` | agent | opus → opus (architect + pentester personas) | `patch_diff`; `validate-fix` writes per-gate statuses only, never a verdict. |
| 19 | `verify` | deterministic | `sec_overlay.verify` + `apply_fix_gates` | Applies the patch to a throwaway copy, re-scans; scores the patch via `scoring.score_fix`. |
| 20 | `demote-noise` | deterministic | `partition.demote_noise` | Re-applies the NOISE_CLASS→informational demotion to anything that reached `candidate` later in the pipeline, before red team sees it. |
| 21 | `redteam` | agent | `agents/redteam.md` (sonnet) + `agents/redteam-adversary.md` (opus) | Sets `runtime_disposition`/`runtime_test`; renders `redteam-plan.md`. Runs **before** `report`. |
| 22 | `report` | deterministic | `sec_overlay.report` | `report.sarif` + `report.md`. Auto-builds `kb/coverage-ledger.json` when absent. |
| 23 | `selfscore` | deterministic | `sec_overlay.selfscore` | Per-run finding-status counts, written back to `state.json`. |
| 24 | `prove` | agent | `agents/prove.md` (opus), **opt-in** | Only runs when `scan_options.prove_findings` is true; the one phase that executes target-derived code, entirely out-of-tree under `ws.repro`. |
| 25 | `artifact-gate` | deterministic | `sec_overlay.artifact_gate` | Deterministic self-check: report/findings/red-team-plan internal consistency, diagram caps. |
| 26 | `artifact-review` | agent | `agents/artifact-review.md` (opus) | The final adversary's judgment on whether the rendered report tells the truth; read-mostly. |
| 27 | `artifact-consistency` | deterministic | REQ-31's terminal gate | Reconciles every cross-reference, next-action, coverage claim, and self-score against each other; halts on contradiction. |
| 28 | `postflight` | deterministic | `sec_overlay.postflight` | Distills the finished run into durable `kb/prior_context.json` for the *next* scan's C1. |

See [running an audit](running-an-audit.md) for the exact commands, the quick deterministic
smoke-scan alternative (prefilter/report only, no agents), and the separate diff-scoped
`review` pipeline.

## What changed from an earlier phase order (context for history, not a changelog)

Three structural changes are worth knowing if you are reading older design docs under
`docs/superpowers/`: a `factcheck` phase existed and was deleted (REQ-42) because it had no
writer reachable from any code path — `docs/decisions/2026-09-01-sec-overlay-major-version-bump.md`
records why removing it crossed a breaking-change boundary (the phase name, its CLI module, its
agent prompt, and a `verification` enum value were all public surfaces); `redteam` moved to run
**before** `report` so the report can cite the red-team plan as an input rather than probing
for its existence on disk (REQ-40); and `validate-fix`, `prove`, `artifact-gate`,
`artifact-review`, and `artifact-consistency` were added as the patch-verification and
final-artifact-truthfulness phases respectively. Treat any phase list or phase number in a spec
or plan file as a snapshot of intent at that date, never as current fact — `PHASE_TABLE` is the
only authoritative source, and `phase_docs --check` fails the build the moment a generated
document drifts from it.

## Change recipe: adding, removing, or reordering a phase

1. Edit `helpers/sec_overlay/phases.py`'s `PHASE_TABLE` tuple (add/remove/reorder a
   `PhaseSpec`). If it's a deterministic phase, wire its `_act_<name>` action into
   `driver.py`'s dispatch; if it's an agent phase, add the prompt under `agents/`.
2. Run `uv run python -m sec_overlay.phase_docs --write` to regenerate the phase table inside
   `SKILL.md`, the skill's `README.md`, `agents/README.md`, and `helpers/README.md`. Add the new
   phase's operator note to `SKILL.md`'s `<!-- BEGIN PHASE NOTES -->` block by hand — notes are
   not auto-generated, only the table is.
3. Run `uv run python -m sec_overlay.phase_docs --check` — it exits 1 and names every stale
   document if step 2 was skipped or incomplete.
4. Run `uv run pytest tests/test_phases.py tests/test_phase_docs.py tests/test_driver.py
   tests/test_phase_artifact_contract.py tests/test_contract_lint.py -q` — these are the tests
   that pin phase order, generated-block freshness, driver dispatch, and the operator-note/table
   consistency contract (note keys and `PHASE_TABLE` names must be exactly the same set, in the
   same order).
5. A phase reorder or deletion is very likely a **breaking change** to the plugin's public
   contract (resumability of an in-flight workspace, any document or schema that names the old
   order) — bump `plugin.json`'s version accordingly per
<!-- openwiki: broken internal link [../marketplace/validation-and-versioning.md] file "../marketplace/validation-and-versioning.md" does not exist. Fix the href or restore the target, then delete this comment. -->
   [validation and versioning](../marketplace/validation-and-versioning.md), and write a
   decision record under `docs/decisions/` if the change crosses a public surface the way the
   `factcheck` removal did.

## The phase-adversary gate

The false-positive ladder (phases 12-14 above) already battle-tests investigate findings. The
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
rejected with **no agent call at all**. Survivors go to `agents/phase-adversary.md` with
`{{PHASE}}` set to `recon`/`architecture`/`threat-model`/`context`; its INVALIDATED/WEAKENED
verdicts are applied back to the phase artifact and recorded into `kb/gates/<phase>.json`. Same
independence guard as `validate.md`: opus, a different model family than the sonnet producer.

**For recon only, a second adversary runs after the phase adversary:** `agents/recall-adversary.md`
(opus, fresh context) judges what recon's `scan-profile.json` **left out**, never what it
claimed — reading `kb/route-census.json` plus the dependency-catalog matches and
`phase_gate.recall_claims`'s omission list. It has no matching-claim-count invariant like the
phase-adversary's verdict tables (an omission row has no matching claim by construction), so it
runs as a separate pass rather than folding into `phase-adversary.md`. Its findings have no
automatic route into the coverage ledger — only the deterministic `recall-gate` phase (table
entry 3) writes gaps there; a reviewer must carry an adversary-only omission forward by hand.

## `scan_options` knobs

Four knobs in `scan_options` let the orchestrator tune cost, coverage, and fan-out. Two carry
hard invariants that are **not** knobs:

- **`adversary_depth`** — `full` (default) runs the opus phase-adversary after every phase
  gate; `gate-by-exception` skips it when a phase adds no material new claims beyond context
  already adversarially validated. **Hard rule:** this only controls which phase-adversary
  invocations fire — it never lets a *finding* reach `confirmed` without a mechanical tool
  receipt. The finding-side FP ladder always runs at full strength regardless of this knob.
- **`model_tier_map`** — phase-to-model-tier overrides (sonnet for
  recon/architecture/threat-model/context-ingest/investigate/critic/redteam; opus for
  validate/patch/phase-adversary/redteam-adversary/context-adversary/trace/validate-fix/
  artifact-review/prove). **Hard invariant — model-family diversity:** the adversarial
  validator must be a different, stronger model family than the sonnet producer. If an override
  would collapse finder and validator into the same family, the harness must detect it, fall
  back to a fresh-context validator, and log the degradation in `state.json` — never let the
  finder be the sole confirmer.
- **`wave_k` / `max_waves`** — override the investigate saturation parameters (`K=2` consecutive
  no-new-fingerprint waves = saturated; `max_waves=5` hard cap, mechanically enforced by
  `driver._record_discovery_wave`/`_investigate_is_saturated` against
  `kb/discovery-ledger.json`, not by the prompt). Raising `wave_k` trades more investigate
  round-trips for recall; lowering `max_waves` tightens the token ceiling.
- **`prove_findings`** — opt-in (default off/absent); enables the `prove` phase (table entry
  24), the one phase that executes target-derived code. See
  [running an audit](running-an-audit.md) and `docs/decisions/2026-08-31-prove-lane-execution.md`
  for the three conditions that must hold together before a proof can promote a finding.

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
  discovers context docs and the prior scan's `kb/prior_context.json`, trust-tagging every item
  (`untrusted-doc` / `prior-scan`). For each claimed control it sets `verify_status`
  (`PRESENT`/`MISSING`/`BYPASSABLE`) against code; MISSING/BYPASSABLE controls become `CTL-####`
  candidate findings (evidence `llm-claimed:doc-claim`, so a doc claim alone cannot confirm
  them). `agents/context-adversary.md` (opus) then pressure-checks that verification before any
  later phase consumes it.
- **C2 postflight** (table entry 28, the final phase) distills settled results into the durable
  `kb/prior_context.json` (confirmed findings, rejected-with-rationale so they are not
  re-litigated, drift-keyed by SHA) for the *next* scan's C1 to read as higher-trust prior
  context (still drift-checked).

## Cross-repo correlation is a separate capability

Cross-repo correlation (`helpers/sec_overlay/correlate/`) is an optional, opt-in, multi-repo
capability that runs **after** N independent per-repo campaigns like the one above already
exist — it is not a `PHASE_TABLE` entry. See [cross-repo correlation](cross-repo-correlation.md)
for its own workspace, edge model, and producer/adversary pair.

## Related pages

- [Running an audit](running-an-audit.md) — the exact commands for each phase, the smoke-scan
  path, and the separate diff-scoped `review` pipeline.
- [Agents](agents.md) — every prompt named above, its model tier, and the investigate gate
  ladder.
- [Helpers](helpers.md) — the deterministic modules that implement every non-agent step, and the
  `phase_docs.py` generator this page's phase table is pinned to.
- [Cross-repo correlation](cross-repo-correlation.md) — the multi-repo capability noted above.
