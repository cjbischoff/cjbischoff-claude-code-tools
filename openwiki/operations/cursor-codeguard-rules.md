---
type: reference
title: Cursor CodeGuard Rules
description: The single always-applied .cursor/rules/ secure-coding rule in this repository (no hardcoded credentials), and how it relates to CodeRabbit's codeguard-reference-audit and to sec-overlay's own references/codeguard/ checklists.
tags: [operations, cursor-rules, codeguard, secure-coding]
---

# Cursor CodeGuard rules

[`.cursor/rules/`](/.cursor/rules/) holds secure-coding rules that Cursor applies while editing
code in this repository. As of this writing the directory holds exactly **one** file:

- **[`codeguard-1-hardcoded-credentials.mdc`](/.cursor/rules/codeguard-1-hardcoded-credentials.mdc)**
  — `alwaysApply: true`, so it is considered for every file regardless of language or glob. It
  states: never store secrets, passwords, API keys, tokens, or other credentials directly in
  source; treat the codebase as public and untrusted. It lists recognizable secret formats to
  actively scan for (AWS keys starting `AKIA`/`AGPA`/etc., Stripe `sk_live_`/`pk_live_` keys,
  Google `AIza...` keys, GitHub `ghp_`/`gho_`/etc. tokens, JWTs, PEM private-key blocks, and
  credentialed connection strings like `mongodb://user:pass@host`), plus softer warning signs
  (variable names containing `password`/`secret`/`key`/`token`/`auth`, unexplained
  base64-looking strings near auth code).

This repository previously shipped a much larger `.cursor/rules/` set — one always-applied rule
each for hardcoded credentials, banned crypto algorithms, and certificate validation, plus
eighteen glob-matched domain checklists (authN/authZ, injection, cloud/IaC, mobile, supply
chain, and so on). That broader set has since been removed, leaving only the credentials rule
above. If you are restoring or extending Cursor rule coverage, the frontmatter shape to match is:
a `rule_id` matching the filename, a `description`, and either `globs` (a glob-matched rule) or
`alwaysApply: true` (an always-considered rule).

## How CodeRabbit checks this rule

CodeRabbit's `codeguard-reference-audit` finishing-touch (see [code review](../governance/code-review.md))
audits changed files under both `references/codeguard/` and `.cursor/rules/` together, checking
that every rule names a concrete replacement for whatever it forbids and that no `rule_id`
collides across files — this check runs regardless of how many files currently live in either
directory.

## How this differs from `references/codeguard/`

The sec-overlay plugin ships its own, separate `codeguard/` checklists under
[`references/`](../plugins/sec-overlay/references.md#codeguard--secure-coding-checklists-for-fixing) —
domain-scoped markdown checklists consumed by the harness's own `patch`/`triage` agents to pick a
correct remediation shape, and by `citations.py` to stamp advisory CodeGuard ids onto findings.
That is a different artifact from the `.cursor/rules/` file on this page: `.cursor/rules/` is a
Cursor-editor rule applied while a human or agent edits code in *this* repository (or a target
repository a plugin ships it into); `references/codeguard/` is data the sec-overlay harness's own
prompts load at investigation/patch time. CodeRabbit's `codeguard-reference-audit` check is the
one place both are cross-checked together for `rule_id` consistency.

## Related pages

- [sec-overlay references](../plugins/sec-overlay/references.md) — the harness's own
  `codeguard/` checklists and machine-checked crypto policy.
- [Code review](../governance/code-review.md) — the `codeguard-reference-audit` finishing-touch
  that inspects both rule sets.
