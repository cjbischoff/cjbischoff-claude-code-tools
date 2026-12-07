---
type: reference
title: Cursor CodeGuard Rules
description: The single always-on Cursor secure-coding rule under .cursor/rules — a hardcoded-credentials check — and the removed 20-rule glob-matched family that preceded it.
tags: [operations, cursor-rules, codeguard, secure-coding]
---

# Cursor CodeGuard rules

[`.cursor/rules/`](/.cursor/rules/) holds secure-coding rules that Cursor applies while editing
code in this repository. Today it holds **one** file:
[`codeguard-1-hardcoded-credentials.mdc`](/.cursor/rules/codeguard-1-hardcoded-credentials.mdc).

## The always-applied rule

`codeguard-1-hardcoded-credentials.mdc` carries `alwaysApply: true` in its frontmatter (plus a
`rule_id` matching its filename), so Cursor considers it for every file regardless of language.
It states a single, absolute rule: never store secrets, passwords, API keys, tokens, or other
credentials directly in source code, and lists recognizable secret formats to actively scan for
(AWS keys, Stripe keys, Google API keys, GitHub tokens, JWTs, PEM private-key blocks,
credentialed connection strings).

This is the highest-priority rule in the family: CodeRabbit's `codeguard-reference-audit`
finishing-touch (see [code review](../governance/code-review.md)) audits changed files under
both `references/codeguard/` and `.cursor/rules/` together, checking that every rule names a
concrete replacement for whatever it forbids and that no `rule_id` collides across files.

## A larger family existed and was removed

Earlier in this repository's history, `.cursor/rules/` carried 21 `codeguard-*.mdc` files: this
one always-applied credentials rule plus two more always-applied rules (banned crypto
algorithms, X.509 certificate validation) and 18 glob-matched, domain-specific rules (API/web
services, authentication, authorization, client-side web security, cloud/Kubernetes, data
storage, DevOps/CI/CD, file handling, framework guidance, IaC security, input
validation/injection, logging, mobile apps, privacy, safe C functions, session management,
supply-chain security, XML/serialization). The repository's `CHANGELOG.md` records the removal
plainly, under `### Removed`: "Drop 21 unused CodeGuard Cursor rules so editor context keeps
only the always-on hardcoded-credentials rule." The other 20 files are gone from the working
tree; only the credentials rule remains, because it was judged the one rule actually earning
its place in every editing session. Do not restore the deleted files from history without a
fresh decision to do so — their removal was deliberate, not an oversight.

## How this differs from `references/codeguard/`

The sec-overlay plugin ships its own, separate `codeguard/` checklists under
[`references/`](../plugins/sec-overlay/references.md#codeguard--secure-coding-checklists-for-fixing) —
seven domain-scoped markdown checklists consumed by the harness's own `patch`/`triage` agents
to pick a correct remediation shape, and by `citations.py` to stamp advisory CodeGuard ids onto
findings. Those are a different artifact from the `.cursor/rules/` file on this page: the
`.cursor/rules/` rule is a Cursor-editor rule applied while a human or agent edits code in *this*
repository; `references/codeguard/` is data the sec-overlay harness's own prompts load at
investigation/patch time. CodeRabbit's `codeguard-reference-audit` check is the one place both
are cross-checked together for `rule_id` consistency, even though the two sets no longer overlap
in scope the way they did when `.cursor/rules/` carried its own cryptography and input-validation
domain rules.

## Related pages

- [sec-overlay references](../plugins/sec-overlay/references.md) — the harness's own
  `codeguard/` checklists and machine-checked crypto policy.
- [Code review](../governance/code-review.md) — the `codeguard-reference-audit` finishing-touch
  that inspects both rule sets.
