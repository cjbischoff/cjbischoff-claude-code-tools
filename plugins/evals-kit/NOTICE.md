# NOTICE

evals-kit is adapted from the skills of the AI Evals course.

- **Upstream:** `ai-evals-course/evals-skills` (<https://github.com/ai-evals-course/evals-skills>)
- **Authors:** Shreya Shankar and Hamel Husain
- **License:** Apache-2.0. The unmodified license text is in [`LICENSE`](LICENSE), a byte copy of
  the upstream file.
- **Pin:** commit `80d5f7b` (full hash `80d5f7b0127c7572ed9e9339937adbfd7240ffeb`)

This plugin is not affiliated with or endorsed by the upstream authors, the course, or its
organizers. Their names appear here as factual attribution only. Apache-2.0 section 6 grants no
trademark rights.

## What changed

The nine upstream skills are rewritten. The method of error analysis first, then labels, then
evaluators, then validation is kept. Every modified file carries a visible change notice, as
Apache-2.0 section 4(b) requires. [`UPSTREAM.md`](UPSTREAM.md) maps every upstream file to its
replacement and lists every intentional deviation. The upstream `agents/openai.yaml` files, the
Codex and agent-marketplace files, the upstream README, and `workflow.png` are not included.

Files that hold no upstream text carry no notice: the scripts, the tests, the eval cases, the
depth-scanner agent, and `references/course-constants.md`. `UPSTREAM.md` lists them as `new`.

## Derived files

Each file below is derived from the upstream file named in `UPSTREAM.md` and carries the notice.

| Plugin file |
|---|
| `skills/start/SKILL.md` |
| `skills/generate-synthetic-data/SKILL.md` |
| `skills/generate-synthetic-data/references/prompts.md` |
| `skills/error-discovery/SKILL.md` |
| `skills/error-discovery/references/ui-spec.md` |
| `skills/error-discovery/references/review-loop.md` |
| `skills/build-review-interface/SKILL.md` |
| `skills/build-review-interface/references/ui-rules.md` |
| `skills/write-code-eval/SKILL.md` |
| `skills/write-judge-prompt/SKILL.md` |
| `skills/write-judge-prompt/references/four-components.md` |
| `skills/validate-evaluator/SKILL.md` |
| `skills/validate-evaluator/references/remedies.md` |
| `skills/validate-evaluator/references/aggregate-rate.md` |
| `skills/eval-audit/SKILL.md` |
| `skills/eval-audit/references/checks.md` |
| `skills/evaluate-rag/SKILL.md` |
| `skills/evaluate-rag/references/metrics.md` |
| `skills/evaluate-rag/references/chunking.md` |
| `skills/evaluate-rag/references/generation.md` |

Change notice text, as it appears at the top of each derived file:

```text
> Derived from ai-evals-course/evals-skills@80d5f7b, `<upstream path>` (Apache-2.0). Modified: <one-line change summary>. Modified by Christopher Bischoff. See NOTICE.md.
```

## Other sources

| Source | License | Use |
|---|---|---|
| `mattpocock/skills`, `writing-for-agents` by Matt Pocock (<https://github.com/mattpocock/skills>) | MIT | A standard only. The skills are written to its vocabulary. No text is copied. |
| `plugins/readme-keeper` and `plugins/plainspoken` in this repository | The repository's own | Plugin layout, the `evals/` case and judge shape, and the schema test pattern. |
| Anthropic skill and plugin documentation | Documentation | Frontmatter, size, and packaging rules. No text is copied. |

## License of this plugin

The whole plugin is licensed under Apache-2.0, including the new scripts. The repository root is
licensed under MIT. The plugin folder carries its own [`LICENSE`](LICENSE).
