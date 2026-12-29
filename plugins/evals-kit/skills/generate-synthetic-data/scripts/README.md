# generate-synthetic-data scripts

`tuples.py` draws dimension tuples in code, so the LLM never samples or de-duplicates. Python 3.11+, standard library only, no network.

## Usage

```text
tuples.py count    DIMENSIONS
tuples.py generate DIMENSIONS --n N [--seed 0] [--exclude FILE] [--prune FILE] --out tuples.jsonl
```

- `DIMENSIONS` is `{"schema_version": 1, "dimensions": [{"name": str, "values": [str]}]}`.
- `count` prints the product size as an exact integer.
- `generate` writes one line per tuple: `{"tuple_id": "t-<index>", "values": {<dimension>: <value>}}`, sorted by index.
- The index is mixed-radix over the dimensions in file order. The first dimension is the most significant digit.
- `n` at or above the remaining size emits every remaining tuple. Otherwise the script draws `n` distinct indices with `random.Random(seed)`. The product is never materialized, so a product of 10^20 works.
- `--exclude` takes a tuples file or a JSON list of ids already used. `--prune` takes a JSON list of ids the LLM rejected. An id outside the product is ignored. An id that is not `t-<digits>` is a bad file.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | ok |
| 1 | bad file: duplicate dimension, empty values, duplicate values, a value that is not a string, bad JSON, bad id |
| 2 | usage |
| 3 | nothing left to draw |

Every error prints one line to stderr.

## Tests

`uv run python3 -m pytest plugins/evals-kit/tests/test_tuples.py -q`
