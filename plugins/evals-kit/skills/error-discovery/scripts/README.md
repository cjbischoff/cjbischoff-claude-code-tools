# scripts

Python 3.11+ standard library only. No network, no installs.

| File | Purpose |
|---|---|
| `render.py` | Parses a markdown subset into a sanitized block tree. `render(text)` builds the tree. `apply_highlights(tree, highlights)` wraps quoted text in `mark` nodes. Imported by `review_server.py`. |
| `cluster.py` | TF-IDF, k-means, and power-iteration PCA. `cluster(records, k, seed, max_cluster)` returns labels, 2-D coordinates, and per-cluster nearest-first indices. `initial_sample(...)` picks the first traces to read. Imported by `review_server.py`. |
| `watch_annotations.py` | Prints one JSON line per annotation or label change. Run it through the Monitor tool. Usage: `watch_annotations.py --dir DIR [--labels PATH] [--interval 2] [--emit-existing]`. Exit 0 on SIGTERM or SIGINT, 1 when `DIR` is missing, 2 on a usage error. |
| `review_server.py` | Local review server (`inspect`, `prepare`, `serve`, `stop`, `push`, `counts`, `selftest`). |
| `assets/` | Static files the server serves. A fixed name-to-path map limits requests to these files. |

## Conventions

- `occurrence` in a highlight is the 0-based index among non-overlapping matches of `quote` in
  the step's plain text. The plain text is every `text` and `code` leaf joined with no separator.
- A tree node has `t` (type) and `c` (a string for `text`, `code`, and `pre` content, otherwise a
  list of children). `h` adds `level`. `a` adds `href`. `mark` adds `id`.
- Tests: `tests/test_render.py`, `tests/test_cluster.py`, `tests/test_watch.py`.
