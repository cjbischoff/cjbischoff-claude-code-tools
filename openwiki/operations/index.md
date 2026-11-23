# Files

- [Cursor CodeGuard Rule](cursor-codeguard-rules.md) - The single always-applied secure-coding rule under .cursor/rules — never hardcode a credential — that Cursor applies while editing code in this repository, and how it relates to CodeRabbit's codeguard audit and the sec-overlay plugin's own references/codeguard checklists.
- [How This Repository Runs OpenWiki](openwiki-refresh.md) - The local-init-then-CI-update workflow this repository uses to generate and refresh its own wiki, the .openwikiignore read boundary, and the no-telemetry stance.
- [Repository Security Automation](security-automation.md) - The GitHub-native and workflow-based security controls protecting this marketplace repository — dependency review, Dependabot, CodeQL default setup, secret scanning, SHA-pinned Actions, and the least-privilege workflow token.
