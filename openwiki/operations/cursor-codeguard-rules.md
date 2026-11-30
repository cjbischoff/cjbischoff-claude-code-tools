---
type: reference
title: Cursor CodeGuard Rule
description: The single always-applied Cursor secure-coding rule under .cursor/rules — banning hardcoded credentials and secrets — and how it relates to sec-overlay's own references/codeguard/ checklists and CodeRabbit's codeguard-reference-audit.
tags: [operations, cursor-rules, codeguard, secure-coding]
---

# Cursor CodeGuard rule

[`.cursor/rules/`](/.cursor/rules/) currently holds one file:
`codeguard-1-hardcoded-credentials.mdc` — a secure-coding rule Cursor applies while editing
code in this repository. Its frontmatter carries `rule_id: codeguard-1-hardcoded-credentials`,
`alwaysApply: true`, and `globs: **/*`, so it is considered for every file regardless of
language. This directory previously held 21 `codeguard-*.mdc` files across two families (three
always-applied rules and eighteen glob-matched domain rules); the glob-matched family and the
other two always-applied rules (crypto algorithms, digital certificates) were removed, leaving
only this one. The root `README.md`'s Artifact inventory table now lists only this single
file, confirming the smaller family is the current, intentional state rather than an
in-progress deletion.

## What the rule does

**Never store secrets, passwords, API keys, tokens, or other credentials directly in source.**
It treats the codebase as public and untrusted — any credential appearing in source is
compromised — and lists recognizable secret formats to actively scan for: AWS keys (`AKIA`,
`AGPA`, ...), Stripe keys (`sk_live_`, `pk_live_`, ...), Google API keys (`AIza...`), GitHub
tokens (`ghp_`, `gho_`, ...), JWTs (three base64 sections, `eyJ...`), PEM private-key blocks,
and credentialed connection strings (`mongodb://user:pass@host`). It also flags warning-sign
variable names (`password`, `secret`, `key`, `token`, `auth`) and long random-looking strings
near authentication code. See the file itself for the exact guidance — this page summarizes,
it does not reproduce the rule body.

## How this differs from `references/codeguard/`

The sec-overlay plugin ships its own, separate `codeguard/` checklists under
[`references/`](../plugins/sec-overlay/references.md#codeguard--secure-coding-checklists-for-fixing) —
seven domain-scoped markdown checklists consumed by the harness's own `patch`/`triage` agents
to pick a correct remediation shape, and by `citations.py` to stamp advisory CodeGuard ids onto
findings. Those are a different artifact from the `.cursor/rules/` file on this page: the
`.cursor/rules/` file is a Cursor-editor rule applied while a human or agent edits code in
*this* repository (or a target repository a plugin ships it into); `references/codeguard/` is
data the sec-overlay harness's own prompts load at investigation/patch time. CodeRabbit's
`codeguard-reference-audit` finishing-touch (see [code review](../governance/code-review.md))
is the one place both are cross-checked together — it still audits changed files under both
`references/codeguard/` and `.cursor/rules/` for a matching `rule_id`/filename and a named
replacement for anything banned, regardless of how many files now live in the latter.

## Related pages

- [sec-overlay references](../plugins/sec-overlay/references.md) — the harness's own
  `codeguard/` checklists and machine-checked crypto policy.
- [Code review](../governance/code-review.md) — the `codeguard-reference-audit` finishing-touch
  that inspects both rule sets.
