---
type: architecture-overview
title: sec-overlay Deterministic Python Core (helpers/)
description: The stdlib-only Python modules that run SAST tools, enforce the tool-receipt gate, and assemble the SARIF and Markdown reports for the sec-overlay harness.
tags: [sec-overlay, helpers, python, tool-receipt-gate, cli]
---

# helpers — the deterministic Python core

If [`agents/`](agents.md) is the judgement and [`references/`](references.md) is the rule book,
[`helpers/`](/plugins/sec-overlay/skills/sec-overlay/helpers/) is everything that *runs*: it
invokes the SAST tools, parses their output, moves findings through the pipeline, enforces the
gates no LLM is trusted to enforce, and writes the final SARIF + Markdown reports.

Two facts are true of every module here:

1. **It never runs or edits the reviewed source.** Static analysis only. Patches are applied to
   a throwaway *copy* to verify them; the target's own files are never executed or written.
2. **The core is stdlib-only.** `pyproject.toml` declares **no runtime dependencies** — only dev
   deps (`pytest`, `ruff`, `ty`). External SAST binaries (semgrep, codeql, osv-scanner,
   ast-grep) are optional backends the code shells out to, not Python imports. Adding a runtime
   dependency needs a strong reason and user sign-off (see
   [developing the skill](developing-the-skill.md)).

```
helpers/
├── pyproject.toml       stdlib-only; dev deps pytest/ruff/ty; line-length 100
├── sec_overlay/         ~90 modules — the pipeline (this page's main subject)
│   └── correlate/       cross-repo correlation subpackage (11 modules) — see cross-repo-correlation.md
├── bench/               dev-only detection benchmark
├── tests/               142 pytest files, 1830 tests
├── fixtures/            golden JSON + a deliberately vulnerable test repo (excluded from this wiki)
└── rules/               vendored semgrep rules (gitignored shallow clone) + smoke.yaml
```

## The pipeline these modules implement

The phase order is generated from one code table — `sec_overlay.phases.PHASE_TABLE` — by
`phase_docs.py`, into this README, `SKILL.md`, the skill's own `README.md`, and
`agents/README.md`. See [pipeline](pipeline.md) for the full 28-phase table with every phase's
operator note; this diagram shows the deterministic spine only, with the LLM agents (rounded
nodes) plugging in between.

```mermaid
flowchart TD
    PF["preflight.py<br/>tools present?"] --> RC["route_census.py<br/>code-derived route inventory"]
    RC --> RA(("recon agent")) --> RCG["route_control.py<br/>recall-gate: demote census/catalog gaps"]
    RCG --> ARCHA(("architecture agent")) --> AG["diagram_gate.py + ste_lint.py<br/>arch-gate"]
    AG --> TMA(("threat_model agent")) --> TMG["diagram_gate.py + ste_lint.py<br/>tm-gate"]
    TMG --> PRE["prefilter.py<br/>run semgrep+codeql+sca+secrets concurrently"]
    PRE --> INV(("investigate agents"))
    INV --> GATE1["findings_gate.py<br/>schema + tool-receipt gate"]
    GATE1 --> DED["dedupe.py<br/>refactor-resistant fingerprint"]
    DED --> CLUS["cluster.py<br/>systemic clustering"]
    CLUS --> LADDER(("critic / judge / validate agents"))
    LADDER --> TRACE(("trace agent<br/>reachability + blocker"))
    TRACE --> CAL["calibrate.py<br/>risk_score 1-10"]
    CAL --> PATCHV(("patch / validate-fix agents"))
    PATCHV --> VER["verify.py<br/>apply patch to COPY, re-scan"]
    VER --> DN["partition.py<br/>demote-noise"]
    DN --> RT(("redteam agents")) --> RTR["redteam.py<br/>render redteam-plan.md"]
    RTR --> REP["report.py<br/>report.sarif + report.md"]
    REP --> SS["selfscore.py"]
    SS --> PRV(("prove agent, opt-in<br/>proof-by-execution"))
    PRV --> AGATE["artifact_gate.py<br/>deterministic self-check"]
    AGATE --> AREV(("artifact-review agent"))
    AREV --> AC["artifact_consistency.py"]
    AC --> POST["postflight.py<br/>prior_context.json, durable"]
```
*The deterministic spine of the pipeline; the LLM agents plug in between the rectangles. Every
step here records completion with `campaign.record_stage(ws, "<phase>")`.*

## The tool-receipt gate

This is the mechanism behind the harness's core safety contract: **a finding reaches
`confirmed`/`fixed` only with at least one mechanical tool receipt.** The receipt set is split
into two tiers, and a Tier-2-only finding is **not enough to confirm alone**:

`helpers/sec_overlay/evidence.py` defines both tiers:

```python
TIER1_RECEIPTS = frozenset({"codeql", "semgrep", "sca", "secrets"})
TIER2_RECEIPTS = frozenset({"ripgrep", "structural-index", "ast-grep", "tree-sitter",
                             "dependency-catalog"})
_MECHANICAL = TIER1_RECEIPTS | TIER2_RECEIPTS
```

`is_tool_receipt(source)` returns `False` for anything `llm`-prefixed and `True` only when the
source's colon-delimited prefix (e.g. `codeql` in `codeql:dataflow`) is in `_MECHANICAL` — this
is the gate that decides a finding is receipt-backed *at all*. `confirms_alone(source)` is the
stricter check that decides whether that one receipt is enough to *confirm without help*: only
a Tier-1 receipt qualifies on its own; a Tier-2-only finding (e.g. a bare `dependency-catalog:`
hit, which merely *locates* a sink inside a declared dependency, never proves reachability)
routes to `needs-deployment-testing` instead of `confirmed` — matching
`findings_gate.py`'s `confirms_alone` rule and `agents/validate.md`'s requirement for a real
Tier-1 receipt before confirming. `as_llm_claim(source)` namespaces an LLM-asserted source as
`llm-claimed:<source>` so it can never masquerade as a receipt, and `confidence_for(sources)`
grades a finding HIGH if any source is a real receipt, MEDIUM if any is `llm-corroborated`,
else LOW. `unknown_receipts(sources)` rejects any source whose prefix names neither tier and
isn't `llm-claimed:`/`llm-corroborated` — except `prove.py`'s `reproduction` receipt, the one
exception, which proves by live execution rather than a static match (`agents/prove.md`, the
opt-in `prove` phase in [pipeline](pipeline.md)).

`helpers/sec_overlay/findings_gate.py`'s `validate_findings(ws)` enforces this at the schema
level for every `findings/*.json` file: it parses each into a `Finding`, validates against
`references/finding.schema.json` (now a **closed** schema — `additionalProperties: false`, so
an undeclared key is a validation error, not silent overflow), and — the safety-contract
check — for any finding with `status in ("confirmed", "fixed")`, requires a Tier-1-qualifying
receipt per `confirms_alone`; if none qualify, it emits an error naming the finding id and its
actual (non-qualifying) sources. It also forbids a `raw`/`confirmed` finding from carrying a
`duplicate_of` (that combination must be `status=duplicate` instead). The CLI
(`python -m sec_overlay.findings_gate --workspace <WS>`) exits 1 if any error exists — this is
the deterministic `findings-gate` phase, which the [pipeline](pipeline.md) now runs
**immediately after investigate**, before dedupe — not at the end of the FP ladder.

For SAST-unsupported languages, a `ripgrep:` receipt proving the sink literally exists is a
valid Tier-2 mechanical ground — but on its own it still routes to
`needs-deployment-testing`, never `confirmed`, under the rule above.

## The Finding / CampaignState schema contract

`helpers/sec_overlay/models.py` defines the `Finding` dataclass and `FindingStatus` /
`Severity` enums — the frozen contract every later phase reads and writes. Key lifecycle
statuses: `candidate → raw → confirmed/rejected → fixed`, plus the terminal
`needs-deployment-testing` (real-but-unprovable-from-source, or a Tier-2-only receipt per the
`confirms_alone` rule above; never confirmed and never folded into rejected) and
`informational` (low-value vendored-rule hits, never re-run, never entering the confirmed
report). Notable fields: `evidence_sources` (namespaced, feeds the gate above), `reachability`
(the trace-phase verdict, `{reachable, blocker, chain}`, with `external-boundary` as a blocker
value for a sink that resolves into an un-ingested dependency), `runtime_disposition` /
`runtime_test` (red-team phase output), `cluster_id` / `affected_sites` (set by `cluster.py`),
and `open_questions` (human-answerable unknowns a live test can't settle, populated by
`trace`/`redteam` — unrelated to `coverage_ledger.py`'s differently-shaped, same-named list).
`verification` and `runtime_disposition` are **closed enums** (`_CLOSED_ENUMS` in `models.py`):
`from_dict` rejects an out-of-enum value rather than silently accepting it.

**`models.py` and `evidence.py` together define the serialization/schema contract.**
`references/finding.schema.json` is itself **closed** (`additionalProperties: false`) and pins
four of its enums directly to the code constants that produce them
(`completeness_tier`↔`fix_disposition.TIERS`, `judge_verdict`↔`calibrate.JUDGE_VERDICTS`,
`reachability.blocker`↔`reachability.BLOCKERS`, `receipt_tier`↔the tier map in `evidence.py`).
Changing a `Finding`/`CampaignState` field, the `_MECHANICAL` set, or any of those four
constants requires updating `references/finding.schema.json` too, and keeping
`tests/test_contracts.py` (prompt↔schema drift: a `Finding` JSON example inside an agent prompt
must parse against real `models.py`), `tests/test_finding_schema.py`, and
`tests/test_contract_lint.py` (the enum-binding checks) green — see
[developing the skill](developing-the-skill.md).

## Module map, grouped by job

~90 modules under `sec_overlay/`. Selected groups (see the module's own docstring for detail
not summarized here):

| Group | Modules | Job |
|---|---|---|
| Data model & serialization | `models.py`, `evidence.py`, `schema.py` | the Finding contract, the two-tier tool-receipt gate, a stdlib-only JSON-Schema validator |
| SAST backends & prefilter | `sast.py`, `codeql.py`, `sca.py`, `secrets.py`, `prefilter.py`, `exclusions.py` | run semgrep/CodeQL/osv-scanner/secrets concurrently; merge deterministically; never-silent backend accounting |
| Route/dependency routing | `route_census.py`, `route_control.py`, `dependency_sinks.py` | code-derived route inventory independent of recon; recall-gate's census/catalog-gap recording; dependency-internal-sink catalog matching |
| Attack-class routing | `clsmap.py`, `detection_coverage.py`, `rule_matcher.py`, `asvs.py`/`codeguard.py`, `citations.py`, `custom_checks.py`, `class_ext.py` | CWE→class mapping, ASVS/CodeGuard citation attachment, in-repo custom-check discovery |
| Graph & structural substrate | `graph.py`, `structural_index.py`, `entrypoints.py`, `astgrep.py`, `reachability.py` | the two-tier code graph answering reachability/attacker-control; ripgrep symbol index |
| FP reduction & finding identity | `normalize.py`, `dedupe.py`, `fingerprint.py`, `cluster.py`, `findings_gate.py`, `partition.py`, `fp_feedback.py`, `phase_gate.py`, `stage_validate.py` | dedup, fingerprinting, systemic clustering, the tool-receipt gate, phase-adversary pre-checks |
| Scoring & prioritization | `calibrate.py`, `cvss.py`, `cvss4_data.py`, `scoring.py`, `fix_disposition.py`, `crypto_policy.py`, `selfscore.py` | deterministic `risk_score`, CVSS v4.0 by formula (vendored FIRST MacroVector data, never LLM arithmetic), the per-run self-score |
| Reporting & diagrams | `report.py`, `sarif.py`, `render_util.py`, `mermaid_index.py`, `diagram_gate.py`, `ste_lint.py` | assemble `report.sarif` + `report.md`; the mermaid structure indexer and per-diagram-kind cap gate; the ASD-STE100 prose linter |
| Patch verification & proof | `verify.py`, `patch_status.py`, `prove.py` | apply a patch to a temp copy and re-scan; the opt-in, out-of-tree proof-by-execution lane |
| Campaign, state & memory | `campaign.py`, `state.py`, `repo_memory.py`, `workspace.py`, `scanscope.py`, `kb.py`, `context.py`, `profile.py`, `diffscope.py`, `githist.py`, `postflight.py` | multi-pass supervision, the on-disk workspace layout, per-repo memory sidecar, context ingestion |
| Phase sequencing & docs | `phases.py`, `driver.py`, `phase_docs.py` | `PHASE_TABLE`, the deterministic-phase runner/loud-halt, and the generator that renders the phase table into every document that states it |
| Coverage & completeness | `coverage_ledger.py`, `coverage_guide.py`, `discovery_ledger.py` | the surface-completeness ledger (the sole coverage source — the older `coverage.py` was deleted), investigate saturation state |
| Hunting aids & tuning | `variant.py`, `bugchain.py`, `novelty.py`, `rule_gaps.py`, `tuning.py` | sibling-search seeds, finding chains, upstream-fix checks, adaptive-tuning scoreboard |
| Diff-review pipeline | `review_agent.py`, `review_budget.py`, `review_comments.py`, `review_coverage.py`, `review_findings.py`, `review_result.py`, `reflection.py`, `positioning.py`, `bundle.py`, `background.py`, `rule_glob.py`, `diffhunks.py`, `file_select.py` | the separate diff-scoped `review` command's producer/plan/reflection prompts, position gating, and profile-based exclusion rules — see [running an audit](running-an-audit.md) |
| Verification, safety & plumbing | `preflight.py`, `redactor.py`, `envelope.py`, `redteam.py`, `parse.py`, `gates.py`, `cost.py` | secret redaction, the untrusted-text envelope, fail-open JSON parsing, wall-clock cost tracking (token/USD accounting was removed) |
| Ops surfaces | `sessions.py`, `pr_poster.py` | list/show a workspace's campaign sessions; post a review result as a PR comment |

`partition.py` is also the mechanism behind the "thoroughly review a codebase" principle's
coverage guarantee: its `unrouted_candidate_classes(ws, agents_to_spawn)` compares the classes
recon actually planned investigate agents for against every class present in the raw candidate
set. Vendored SAST rules often carry no `cls`/CWE and land in a `security-other`/`unknown`
bucket that recon never explicitly planned for — and that bucket can hold high-value hits
(command execution, weak crypto) just as easily as noise. If `unrouted_candidate_classes`
returns anything non-empty, the orchestrator logs the counts and spawns a general-triage
`investigate` agent (`{{ATTACK_CLASS}}=security-other`) over exactly those candidates, so a
class recon missed is never silently dropped from the audit — it is either routed to its own
agent or explicitly triaged by the safety-net agent, never orphaned.

The `external-boundary` disposition — a sink that resolves into an un-ingested dependency — is
now set directly by `agents/trace.md` rather than by a deterministic scope-checking module (an
earlier `scope.py` with an `is_external_package` helper was deleted after it lost its only
caller; `scanscope.py`, which pins `repo_root`/`scan_scope` per campaign, is unrelated and still
live). `trace.md` records the package in `preconditions` and leaves `reachable` absent rather
than guessing, and `findings_gate.py` rejects an `external-boundary` finding whose
`open_questions` carries no complete entry (see `agents/trace.md` / `agents/validate.md` in
[agents](agents.md)).

`correlate/` (11 modules: `ingest.py`, `edges.py`, `rethreshold.py`, `manifest.py`,
`artifacts.py`, `mermaid.py`, `xrepo_sarif.py`, `workspace.py`, `cli.py`) is a separate
cross-repo correlation subpackage with its own promote/demote invariant — see
[cross-repo correlation](cross-repo-correlation.md) rather than the single-repo groups above.

## Change recipe: adding a pipeline phase or reordering one

See [pipeline](pipeline.md#change-recipe-adding-removing-or-reordering-a-phase) for the full
recipe (`phases.py`'s `PHASE_TABLE` → `phase_docs --write` → `phase_docs --check` →
`test_phases.py`/`test_phase_docs.py`/`test_driver.py`). This is the one extension seam that
touches four generated documents at once, so skipping the regeneration step is the most common
way to ship a stale document here.

## CLI-callable modules

Twenty-three modules expose `python -m sec_overlay.<module>` (a `__main__`) — the deterministic
steps the orchestrator calls between agent phases: `cli` (scan/review/memory), `preflight`,
`postflight`, `calibrate`, `dedupe`, `verify`, `report`, `redteam`, `bugchain`, `astgrep`,
`structural_index`, `citations`, `findings_gate`, `rule_gaps`, `redactor`, `graph`,
`artifact_gate`, `diagram_gate`, `ste_lint`, `route_census`, `dependency_sinks`, `pr_poster`,
`phase_docs`. See [running an audit](running-an-audit.md) for how the orchestrator sequences
these across a full pass, and `correlate`'s own dedicated CLI in
[cross-repo correlation](cross-repo-correlation.md).

## Related pages

- [Pipeline](pipeline.md) — the phase-by-phase order these modules implement.
- [Agents](agents.md) — the LLM prompts that plug in between the deterministic steps above.
- [References](references.md) — the schema/policy files these modules read.
- [Running an audit](running-an-audit.md) — exact commands, preflight checks, environment prerequisites.
- [Developing the skill](developing-the-skill.md) — tests, linting, the bench harness, and the stdlib-only rule.
- [Cross-repo correlation](cross-repo-correlation.md) — the `correlate/` subpackage in detail.
