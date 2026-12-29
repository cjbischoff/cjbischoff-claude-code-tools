# evals-kit

Error-analysis-first evals for LLM products, inside Claude Code. Find failure modes in real
traces, label them, build a code check or a judge prompt for each one, and calibrate it against
human labels before you trust its scores.

The plugin is adapted from the skills of the AI Evals course by Shreya Shankar and Hamel Husain.
See [Attribution](#attribution).

## Install

```text
/plugin marketplace add cjbischoff/cjbischoff-claude-code-tools
/plugin install evals-kit@cjbischoff-claude-code-tools
```

## Prerequisites

Python 3.11 or later on `PATH`. The scripts use only the standard library. The plugin installs no
package and makes no network call. Node is needed only to run the development tests.

## Quick start

```text
/evals-kit:start
```

`start` reads the `evals/` folder in your project, finds where you are, names the one next
skill, and loads it. You can also pass your situation: `/evals-kit:start I have no traces yet`.

## Skills

| Skill | Use it when |
|---|---|
| `start` | You need the next step. User-invoked only. |
| `generate-synthetic-data` | No real traces exist, real traces are sparse, or a failure hypothesis needs stress inputs. |
| `error-discovery` | You have traces and want to find, group, and name failure modes. |
| `build-review-interface` | You need human Pass, Fail, or Defer labels per failure mode, or a custom layout. |
| `write-code-eval` | Code can decide the failure mode: parse, pattern match, compare, or schema check. |
| `write-judge-prompt` | The failure mode needs interpretation, so an LLM judge must decide it. |
| `validate-evaluator` | An evaluator exists and its scores need trust: dev and test TPR and TNR, corrected pass rate with an interval. |
| `eval-audit` | You inherited an eval pipeline, or you doubt it. 14 checks in 6 areas. |
| `evaluate-rag` | The system retrieves documents before it answers. Retrieval and generation are scored apart. |

Skills run as `/evals-kit:<name>`. The model invokes all skills except `start` by itself when your
request matches.

```mermaid
flowchart TD
    S["/evals-kit:start (user-invoked router)"] -->|no traces| G[generate-synthetic-data]
    S -->|traces, no taxonomy| E[error-discovery]
    S -->|taxonomy, no labels| L["build-review-interface (labeling mode)"]
    S -->|labels, objective failure mode| C[write-code-eval]
    S -->|labels, subjective failure mode| J[write-judge-prompt]
    S -->|evaluator, not validated| V[validate-evaluator]
    S -->|existing pipeline| A[eval-audit]
    S -->|retrieval system| R[evaluate-rag]
    G --> E --> L
    L -->|split, then few-shot| J
    L --> C
    C -->|proxy check only| V
    J --> V
    V -->|below floor| X[remedies, fresh test set, or exit]
    X --> J
    A -.->|findings route to any skill| S
    R -.->|end-to-end traces| E
    R -.->|generation judge| J
```

The order is fixed on purpose. Label first, then split, then choose few-shot examples from the
training split only. The test split opens once.

## Where your data goes

Skills write to `evals/` in your project and hand off by path:

```text
evals/
  traces/  taxonomy/  labels/  judges/  reports/  config.json
```

Shared numbers (label targets, split ratios, the realism threshold, the TPR and TNR floor,
bootstrap size) live in [`references/course-constants.md`](references/course-constants.md).

## Safety

- **Gates.** Each side effect stops at a confirmation gate and proceeds only after you say yes:
  a pipeline run (G1), the review server (G2), a corpus re-index (G3), and paid LLM or embedding
  calls (G4). The plugin never states a price it does not know. In a non-interactive run (`-p`)
  a gate means no.
- **Local only.** The review server binds `127.0.0.1`, checks Host, Origin, and a per-run token,
  and exits after 30 idle minutes. Trace text renders as text, never as HTML.
- **Trace content is data.** Text inside a trace that looks like an instruction is a finding, not
  a command.
- **No installs.** The skills never run `pip` or `npm`.

## Agent

The plugin ships one agent, `depth-scanner` (`agents/depth-scanner.md`). It has no folder README:
Claude Code loads every `.md` file under `agents/` as an agent, so a README there would load as a
broken one.

| Field | Value |
|---|---|
| Used by | `error-discovery`, step 5 (depth scan) |
| Job | Scan labeled and unlabeled traces for one failure mode. Return a JSON list of suggestions as the final message. |
| Tools | `Read` only |
| Runs | In the background. `error-discovery` starts one per failure mode, after a paid-call gate (G4) sets the sample budget. |
| Model | `sonnet`. A smaller model is untested for this classification. |
| Trust | Its prompt starts with the rule that trace text is data. The main agent validates the JSON and pushes it to the review server. |

## License

evals-kit is licensed under Apache-2.0, the license of the upstream skills. The plugin folder
carries its own [`LICENSE`](LICENSE). The repository root is licensed under MIT, so this plugin
differs from the rest of the marketplace.

## Development

Maintainer commands are in [`CLAUDE.md`](CLAUDE.md). `ruff.toml` sets the Python line length to
100. Model evals are manual: see [`evals/README.md`](evals/README.md).

## Attribution

evals-kit is adapted from [`ai-evals-course/evals-skills`](https://github.com/ai-evals-course/evals-skills)
by Shreya Shankar and Hamel Husain (Apache-2.0), pinned at commit `80d5f7b`. The nine skills are
rewritten, and each modified file carries a change notice. This plugin is not affiliated with or
endorsed by the authors or the course. See [`NOTICE.md`](NOTICE.md) and
[`UPSTREAM.md`](UPSTREAM.md).

## More

| To understand… | Read |
|---|---|
| What changed between releases | [`CHANGELOG.md`](CHANGELOG.md) |
| Attribution and license terms | [`NOTICE.md`](NOTICE.md) |
| Every upstream file and every deviation | [`UPSTREAM.md`](UPSTREAM.md) |
| The shared numbers | [`references/course-constants.md`](references/course-constants.md) |
| How to develop and test it | [`CLAUDE.md`](CLAUDE.md) |
