---
type: reference
title: Cursor CodeGuard Rule
description: The single always-applied Cursor secure-coding rule under .cursor/rules — a hardcoded-credentials ban — and how it differs from the sec-overlay plugin's own references/codeguard/ checklists.
tags: [operations, cursor-rules, codeguard, secure-coding]
---

# Cursor CodeGuard rule

[`.cursor/rules/`](/.cursor/rules/) holds one `codeguard-*.mdc` file today:
[`codeguard-1-hardcoded-credentials.mdc`](/.cursor/rules/codeguard-1-hardcoded-credentials.mdc),
a secure-coding rule Cursor applies while editing code in this repository. Its frontmatter
carries `rule_id: codeguard-1-hardcoded-credentials`, `globs: **/*`, and `alwaysApply: true` —
it is considered for every file regardless of language. The rule bans hardcoding secrets,
passwords, API keys, tokens, private keys, and connection strings directly in source, and lists
recognizable secret formats to scan for (AWS keys, Stripe keys, Google API keys, GitHub tokens,
JWTs, PEM key blocks, credentialed connection strings).

An earlier state of this repository tracked 21 `codeguard-*.mdc` files here — an always-applied
family (hardcoded credentials, banned crypto algorithms, digital-certificate validation) plus
eighteen glob-matched, domain-scoped rules (API/web services, authentication, authorization,
client-side web security, cloud/Kubernetes, data storage, DevOps CI/CD, file handling, framework
guidance, IaC, input validation, logging, mobile, privacy, safe-C functions, session management,
supply chain, XML/serialization). All but the hardcoded-credentials rule have since been
removed, leaving the single always-on file above. If you are extending Cursor rule coverage
again, `root README.md`'s Directory Guide entry for `.cursor/rules/` and CodeRabbit's
`codeguard-reference-audit` finishing-touch (below) are the two places that need to stay in
sync with whatever rule set exists.

## The `codeguard-reference-audit` check

CodeRabbit's `codeguard-reference-audit` finishing-touch (see
[code review](../governance/code-review.md)) still audits changed files under
`references/codeguard/` and `.cursor/rules/` together on every pull request, checking that every
rule document carries a `rule_id` matching its filename, states whether a pattern is banned or
merely deprecated, and names a concrete replacement for anything it forbids — and flags any
`rule_id` collision across files. This check's scope is unchanged even though `.cursor/rules/`
now holds only one file; it still applies to the current rule and to anything added later.

## How this differs from `references/codeguard/`

The sec-overlay plugin ships its own, separate `codeguard/` checklists under
[`references/`](../plugins/sec-overlay/references.md#codeguard--secure-coding-checklists-for-fixing) —
seven domain-scoped markdown checklists consumed by the harness's own `patch`/`triage` agents
to pick a correct remediation shape, and by `citations.py` to stamp advisory CodeGuard ids onto
findings. Those are a different artifact from the `.cursor/rules/` file on this page: the
`.cursor/rules/` file is a Cursor-editor rule applied while a human or agent edits code in *this*
repository (or a target repository a plugin ships it into); `references/codeguard/` is data the
sec-overlay harness's own prompts load at investigation/patch time. CodeRabbit's
`codeguard-reference-audit` check is the one place both are cross-checked together for
`rule_id` consistency.

## Related pages

- [sec-overlay references](../plugins/sec-overlay/references.md) — the harness's own
  `codeguard/` checklists and machine-checked crypto policy.
- [Code review](../governance/code-review.md) — the `codeguard-reference-audit` finishing-touch
  that inspects both rule sets.
