---
type: process-guide
title: Plugin Validation and the Semver Version-Bump Rule
description: How to validate a plugin and marketplace manifest before release, and the Conventional-Commits-driven rule for bumping a plugin's version, including which mechanism actually enforces it.
tags: [marketplace, versioning, semver, plugin-json, validation]
---

# Plugin validation and versioning

## Validating manifests

Before any release, run:

```bash
claude plugin validate .
```

from the repository root. This is the Claude Code CLI's own manifest validator — it checks
`.claude-plugin/marketplace.json` and every plugin's `.claude-plugin/plugin.json` for schema
correctness (valid JSON, required fields present, a marketplace entry existing for each plugin
directory). The root [`README.md`](/README.md) lists this as the first Development command,
and the root [`CLAUDE.md`](/CLAUDE.md) Desired outcome states plainly: "Each plugin passes
`claude plugin validate .` before release." As of this writing the repository's Status section
records that "plugin and marketplace manifests validate."

`claude plugin validate .` is the authoritative, pre-release gate.

## The shipping-file version-bump rule

A **shipping file** is any tracked file a user actually receives when they install a plugin.
For `sec-overlay` that is: `.claude-plugin/plugin.json`, `SKILL.md`, and everything under
`skills/`, `agents/`, `helpers/`, and `references/` — including their folder `README.md`
files. A plugin's own `CLAUDE.md` (its **operating manual**, read only when working *inside*
the skill) is explicitly **not** a shipping file: editing it alone does not bump the version.
This distinction is stated identically in the root [`CLAUDE.md`](/CLAUDE.md) Conventions
section and the skill's own
[`CLAUDE.md`](/plugins/sec-overlay/skills/sec-overlay/CLAUDE.md) §1.

The rule: **a commit that changes a shipping file in a plugin must bump that plugin's
`version` in the same commit**, using the commit's own Conventional Commit type to pick the
semver increment:

| Commit type / marker | Bump |
|---|---|
| `!` after type/scope, or a `BREAKING CHANGE:` footer | major |
| `feat` | minor |
| any other type (`fix`, `chore`, `docs`, `style`, `refactor`, `perf`, `test`) | patch |

The edit lands in `plugins/<name>/.claude-plugin/plugin.json`'s `version` field, in the same
commit as the shipping-file change. `marketplace.json` never needs an edit for this — it does
not pin plugin versions.

As a concrete example of the rule being applied: the plugin's `plugin.json` currently reads
`"version": "0.2.0"`. The root README's Status section explains the jump from the prior
`0.1.1` governance release: "Plugin versions bump automatically on shipping-file changes
(Conventional-Commits semver); this review-improvements release ships sec-overlay as 0.2.0,
above the 0.1.1 governance release on `main`" — a `feat`-driven minor bump accumulated across
that branch's shipping-file changes.

## Where this rule is (and is not) enforced — important nuance

Unlike the [doc-update-guard and commit-message hooks](../governance/hooks-and-commits.md),
**the version-bump rule is not checked by a pre-commit hook.** Searching
`scripts/hooks/pre-commit-check.sh` and `scripts/hooks/commit-msg-check.sh` turns up no
reference to `plugin.json` or `version` at all — a commit that changes a sec-overlay shipping
file without touching `plugin.json`'s `version` will pass both hooks and the GitHub ruleset on
`main` without complaint.

The rule is instead declared as **policy** in the root README's Governance section and root
`CLAUDE.md`'s Conventions section, and no automated check enforces it. The GitHub ruleset requiring a pull request is the
only *required* gate on `main`. It does not look at versions. A missed version bump is
not blocked by any hook or check. The author and the reviewer must verify the bump by hand.

## Related pages

- [Marketplace overview](overview.md) — manifest structure and the plugin-directory boundary.
- [Commit governance](../governance/hooks-and-commits.md) — what the pre-commit hooks *do*
  enforce mechanically.
