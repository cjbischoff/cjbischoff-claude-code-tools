---
type: reference
title: Cursor CodeGuard Rules
description: The single always-on secure-coding rule under .cursor/rules — a ban on hardcoded secrets, credentials, and API keys — and how it differs from the sec-overlay plugin's own references/codeguard/ checklists.
tags: [operations, cursor-rules, codeguard, secure-coding]
---

# Cursor CodeGuard rules

[`.cursor/rules/`](/.cursor/rules/) holds one `codeguard-*.mdc` file:
[`codeguard-1-hardcoded-credentials.mdc`](/.cursor/rules/codeguard-1-hardcoded-credentials.mdc),
a secure-coding rule Cursor applies while editing code in this repository. Its frontmatter
carries `rule_id: codeguard-1-hardcoded-credentials`, a `description`, and `alwaysApply: true` —
it is considered for every file regardless of language. It states: never store secrets,
passwords, API keys, tokens, or other credentials directly in source; treat the codebase as
public and untrusted; and lists recognizable secret formats (AWS keys, Stripe keys, GitHub
tokens, JWTs, PEM key blocks, credentialed connection strings) to actively scan for.

An earlier revision of this repository shipped a much larger family here — three
`alwaysApply: true` rules (hardcoded credentials, banned crypto algorithms, certificate
validation) plus eighteen glob-matched, domain-scoped rules (authN/authZ, input validation,
supply chain, IaC, mobile, and more). The root [`README.md`](/README.md)'s Artifact inventory
now lists only the single file above, which is this page's source of truth for current scope —
treat any other `codeguard-*.mdc` filename as historical, not present.

## How this differs from `references/codeguard/`

The sec-overlay plugin ships its own, separate `codeguard/` checklists under
[`references/`](../plugins/sec-overlay/references.md#codeguard--secure-coding-checklists-for-fixing) —
seven domain-scoped markdown checklists consumed by the harness's own `patch`/`triage` agents
to pick a correct remediation shape, and by `citations.py` to stamp advisory CodeGuard ids onto
findings. That is a different artifact from the `.cursor/rules/` file on this page: the
`.cursor/rules/` file is a Cursor-editor rule applied while a human or agent edits code in
*this* repository; `references/codeguard/` is data the sec-overlay harness's own prompts load
at investigation/patch time. CodeRabbit's `codeguard-reference-audit` finishing-touch (see
[code review](../governance/code-review.md)) is the one place both are cross-checked together
for `rule_id` consistency and that every rule names a concrete replacement for whatever it
forbids.

## Related pages

- [sec-overlay references](../plugins/sec-overlay/references.md) — the harness's own
  `codeguard/` checklists and machine-checked crypto policy.
- [Code review](../governance/code-review.md) — the `codeguard-reference-audit` finishing-touch
  that inspects both rule sets.
