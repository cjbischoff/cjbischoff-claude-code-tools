# tests/

Offline checks for the plugin. They need no network and no API key. Server tests bind
`127.0.0.1` on a free port.

## Run

```bash
cd plugins/evals-kit
uv run --with pytest pytest -q     # Python tests
node --test tests/js/*.test.js            # client logic, Node built-in runner, no packages
ruff check .                       # style, line length 100
```

Node is needed only for development and CI. The plugin itself needs Python 3.11 or later.

## Files

| File | Checks |
|------|--------|
| `test_evalstats.py` | `evalstats.py`: Rogan-Gladen correction, 15/45/40 split, seeded and stable splits, `assigned_sha256`, TPR and TNR, Wilson intervals, bootstrap CI, exit codes 1 to 5, fresh-test lock, spectrum-bias exclusion, borderline guarantee, and hostile-input time limits |
| `test_review_server.py` | `review_server.py` (the inline-script check ignores case): 127.0.0.1 bind, Host, Origin, token, content-type, size, and schema guards, CSP headers, atomic writes, suggestion withholding, labeling POST, asset allowlist, path traversal, idle exit, and `stop` |
| `test_watch.py` | `watch_annotations.py`: silent first start, `--emit-existing`, events for added, changed, and deleted items, label events, partial-file retry, persisted state, SIGTERM, and stat-count behavior |
| `test_render.py` | `render.py`: raw HTML and unsafe links become text, only the tag allowlist appears, and a hostile-input time limit |
| `test_cluster.py` | `cluster.py`: seeded k-means and PCA, sample pick counts, the 2,000-trace fit cap, and the structure-feature weight |
| `test_tuples.py` | `tuples.py`: product count, seeded draw, `--exclude` and `--prune`, a 10^10 product without materializing, and exit codes |
| `test_skills.py` | Plugin structure: manifest, marketplace entry, frontmatter, descriptions, `start` invocation flag, the `agents/` folder, change notices on derived files, `UPSTREAM.md` and `NOTICE.md`, constants versus scripts, reference depth, path existence, tables of contents, em dashes, `LICENSE` hash, and banned strings |
| `test_evals.py` | `evals/cases.json`: schema, at least 3 cases per skill, real skill names, unique ids, and the required categories |
| `js/app.test.js` | Client logic of the review app: keyboard focus guard, token header, no Cmd+S handler, one save per change, and no `innerHTML` |

## Fixtures

`fixtures/` holds small trace, label, and config files that the script tests read.

## Notes

`test_skills.py` reads whatever skill files exist, so it runs while the plugin is still being
written. The test `test_expected_files_exist` fails until every file that `UPSTREAM.md` lists as
non-dropped exists.
