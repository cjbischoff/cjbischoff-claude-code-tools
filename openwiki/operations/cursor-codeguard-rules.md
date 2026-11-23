---
type: reference
title: Cursor CodeGuard Rule
description: The single always-applied secure-coding rule under .cursor/rules — never hardcode a credential — that Cursor applies while editing code in this repository, and how it relates to CodeRabbit's codeguard audit and the sec-overlay plugin's own references/codeguard checklists.
tags: [operations, cursor-rules, codeguard, secure-coding, credentials]
---

# Cursor CodeGuard rule

[`.cursor/rules/`](/.cursor/rules/) holds one file, `codeguard-1-hardcoded-credentials.mdc`: a
secure-coding rule that Cursor applies while editing code in this repository. Its frontmatter
carries `rule_id: codeguard-1-hardcoded-credentials`, `globs: **/*`, and `alwaysApply: true`, so
it is considered for every file regardless of language.

## What it enforces

**Never store secrets, passwords, API keys, tokens, or other credentials directly in source
code.** The rule treats the codebase as public and untrusted — any credential that appears in
source is compromised and must move to a secure alternative. It lists recognizable secret
formats to actively scan for (AWS access keys, Stripe keys, Google API keys, GitHub tokens,
JWTs, PEM private-key blocks, credentialed connection strings) and warning signs in code
(variable names containing `password`/`secret`/`key`/`token`/`auth`, long random-looking
strings, base64 blobs near authentication code). It requires the agent to explain how the rule
was applied and why, whenever it fires.

This single rule is the highest-priority family CodeRabbit's `codeguard-reference-audit`
finishing-touch (see [code review](../governance/code-review.md)) checks: it audits changed
files under both `references/codeguard/` and `.cursor/rules/` together, confirming every rule
names a concrete replacement for whatever it forbids and that no `rule_id` collides across
files.

## A prior, larger rule set was consolidated here

`.cursor/rules/` previously held 21 `codeguard-*.mdc` files — three always-applied rules
(hardcoded credentials, banned crypto algorithms, certificate validation) plus eighteen
glob-matched rules, one per security domain (API/web services, authentication, authorization,
client-side security, cloud/Kubernetes, data storage, DevOps/CI/CD, file handling, framework
guidance, IaC security, input validation, logging, mobile apps, privacy, safe C functions,
session management, supply-chain security, XML/serialization). All twenty were removed,
leaving only the hardcoded-credentials rule. If you are extending Cursor's secure-coding
guidance again, the removed files' topic list above is a reasonable starting point for what a
restored or replacement rule set would need to cover — but do not assume any of that content
still exists anywhere in this repository; it does not.

## How this differs from `references/codeguard/`

The sec-overlay plugin ships its own, separate `codeguard/` checklists under
[`references/`](../plugins/sec-overlay/references.md#codeguard--secure-coding-checklists-for-fixing) —
seven domain-scoped markdown checklists consumed by the harness's own `patch`/`triage` agents
to pick a correct remediation shape, and by `citations.py` to stamp advisory CodeGuard ids onto
findings. Those are a different artifact from the `.cursor/rules/` file on this page: the
`.cursor/rules/` file is a Cursor-editor rule applied while a human or agent edits code in
*this* repository (or a target repository a plugin ships it into); `references/codeguard/` is
data the sec-overlay harness's own prompts load at investigation/patch time. CodeRabbit's
`codeguard-reference-audit` check is the one place both are cross-checked together for
`rule_id` consistency.

## Related pages

- [sec-overlay references](../plugins/sec-overlay/references.md) — the harness's own
  `codeguard/` checklists and machine-checked crypto policy.
- [Code review](../governance/code-review.md) — the `codeguard-reference-audit` finishing-touch
  that inspects both rule sets.
