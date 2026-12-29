#!/usr/bin/env python3
"""Dimension tuple generator for the generate-synthetic-data skill.

Subcommands: ``count`` prints the size of the tuple product. ``generate`` draws tuples without
ever materializing the product. Python 3.11+ standard library only, no network.

Exit codes: 0 ok. 1 bad file. 2 usage. 3 nothing left to draw.

Example:
    python3 tuples.py generate dimensions.json --n 100 --out tuples.jsonl
"""

import argparse
import json
import math
import random
import re
import sys
from pathlib import Path

# --- local constants (none of these appear in references/course-constants.md) ---
SCHEMA_VERSION = 1  # dimensions.json schema version this script reads
TUPLE_ID_PREFIX = "t-"  # tuple_id is this prefix plus the mixed-radix index
DEFAULT_SEED = 0  # default `generate --seed`
EXIT_OK, EXIT_BAD_FILE, EXIT_USAGE, EXIT_EMPTY = 0, 1, 2, 3
ID_PATTERN = re.compile(rf"{re.escape(TUPLE_ID_PREFIX)}(\d+)")


class TuplesError(Exception):
    """An error that ends the run with one stderr line and an exit code."""

    def __init__(self, message, code=EXIT_BAD_FILE):
        """Stores the message and the exit code.

        Args:
            message: One-line description printed to stderr.
            code: Process exit code.
        """
        super().__init__(message)
        self.code = code


def load_dimensions(path):
    """Loads and validates a dimensions file.

    Args:
        path: Path of ``dimensions.json``.

    Returns:
        A list of (name, values) pairs in file order.

    Raises:
        TuplesError: If the file is unreadable, not valid JSON, has the wrong schema version,
            holds no dimension, or has a duplicate dimension, an empty or duplicate value list,
            or a value that is not a string.
    """
    try:
        doc = json.loads(Path(path).read_text())
    except OSError as e:
        raise TuplesError(f"cannot read {path}: {e.strerror}") from e
    except ValueError as e:
        raise TuplesError(f"{path} is not valid JSON") from e
    if not isinstance(doc, dict) or not isinstance(doc.get("dimensions"), list):
        raise TuplesError(f"{path} has no dimensions list")
    if doc.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise TuplesError(f"{path} has unsupported schema_version {doc['schema_version']!r}")
    dims, names = [], set()
    for d in doc["dimensions"]:
        name = d.get("name") if isinstance(d, dict) else None
        values = d.get("values") if isinstance(d, dict) else None
        if not isinstance(name, str) or not name:
            raise TuplesError(f"{path}: a dimension has no name")
        if name in names:
            raise TuplesError(f"{path}: duplicate dimension {name!r}")
        if not isinstance(values, list) or not values:
            raise TuplesError(f"{path}: dimension {name!r} has no values")
        if not all(isinstance(v, str) for v in values):
            raise TuplesError(f"{path}: dimension {name!r} has a value that is not a string")
        if len(set(values)) != len(values):
            raise TuplesError(f"{path}: dimension {name!r} has duplicate values")
        names.add(name)
        dims.append((name, values))
    if not dims:
        raise TuplesError(f"{path} holds no dimensions")
    return dims


def product_size(dims):
    """Returns the product of the value counts as an exact Python int."""
    return math.prod(len(v) for _, v in dims)


def decode(dims, index):
    """Decodes a mixed-radix index. The first dimension is the most significant digit.

    Args:
        dims: Result of load_dimensions.
        index: Tuple index in range(product_size(dims)).

    Returns:
        A dict mapping each dimension name to its value.
    """
    values = {}
    for name, vals in reversed(dims):
        index, digit = divmod(index, len(vals))
        values[name] = vals[digit]
    return {name: values[name] for name, _ in dims}


def read_ids(path):
    """Reads tuple indices from a tuples JSONL file or a JSON list of ids.

    Args:
        path: A JSON list of ``t-<n>`` strings, or JSONL lines holding ``tuple_id``.

    Returns:
        A set of int indices.

    Raises:
        TuplesError: If the file is unreadable or an id is not ``t-<digits>``.
    """
    try:
        text = Path(path).read_text().strip()
    except OSError as e:
        raise TuplesError(f"cannot read {path}: {e.strerror}") from e
    try:
        if text.startswith("["):
            items = json.loads(text)
        else:
            items = [json.loads(line) for line in text.splitlines() if line.strip()]
    except ValueError as e:
        raise TuplesError(f"{path} is not a JSON list or JSONL") from e
    out = set()
    for item in items:
        tid = item.get("tuple_id") if isinstance(item, dict) else item
        m = ID_PATTERN.fullmatch(tid) if isinstance(tid, str) else None
        if not m:
            raise TuplesError(f"{path}: {tid!r} is not a tuple id like {TUPLE_ID_PREFIX}12")
        out.add(int(m.group(1)))
    return out


def draw(available, n, rng):
    """Draws n distinct positions from range(available) without materializing it.

    Args:
        available: Population size, any int above zero.
        n: Draw size, below available.
        rng: A random.Random.

    Returns:
        A list of n distinct ints.
    """
    if available <= sys.maxsize:
        return rng.sample(range(available), n)
    # ponytail: rejection loop, valid because n is tiny against a population over 2^63.
    picked = set()
    while len(picked) < n:
        picked.add(rng.randrange(available))
    return list(picked)


def skip_removed(positions, removed):
    """Maps positions in the compacted index space back to real indices.

    Args:
        positions: Ints in range(size - len(removed)).
        removed: Sorted list of removed indices, all below size.

    Returns:
        A list of real indices, same order as positions.
    """
    out = []
    for pos in positions:
        idx = pos
        for r in removed:
            if r <= idx:
                idx += 1
            else:
                break
        out.append(idx)
    return out


def select(size, n, seed, removed):
    """Chooses the tuple indices to emit.

    Args:
        size: Product size.
        n: Requested count.
        seed: Seed for random.Random.
        removed: Set of excluded and pruned indices.

    Returns:
        A sorted list of indices, or an iterator over all indices when n covers the rest.

    Raises:
        TuplesError: With exit 3 when no index is left.
    """
    gone = sorted(i for i in removed if i < size)
    available = size - len(gone)
    if available <= 0:
        raise TuplesError("nothing left to draw", EXIT_EMPTY)
    if n >= available:
        skip = set(gone)
        return (i for i in range(size) if i not in skip)
    return sorted(skip_removed(draw(available, n, random.Random(seed)), gone))


def cmd_count(args):
    """Prints the size of the tuple product."""
    print(product_size(load_dimensions(args.dimensions)))
    return EXIT_OK


def cmd_generate(args):
    """Writes the drawn tuples as JSONL."""
    dims = load_dimensions(args.dimensions)
    removed = set()
    for path in (args.exclude, args.prune):
        if path:
            removed |= read_ids(path)
    indices = select(product_size(dims), args.n, args.seed, removed)
    count = 0
    with open(args.out, "w") as f:
        for i in indices:
            row = {"tuple_id": f"{TUPLE_ID_PREFIX}{i}", "values": decode(dims, i)}
            f.write(json.dumps(row) + "\n")
            count += 1
    print(f"wrote {count} tuples to {args.out}")
    return EXIT_OK


def _positive_int(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError(f"{text} is not a positive integer")
    return n


def build_parser():
    """Builds the argparse parser for both subcommands."""
    p = argparse.ArgumentParser(prog="tuples.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count", help="print the size of the tuple product")
    c.add_argument("dimensions")
    c.set_defaults(fn=cmd_count)
    g = sub.add_parser("generate", help="draw tuples")
    g.add_argument("dimensions")
    g.add_argument("--n", type=_positive_int, required=True)
    g.add_argument("--seed", type=int, default=DEFAULT_SEED)
    g.add_argument("--exclude", help="tuples file or JSON list of ids already used")
    g.add_argument("--prune", help="JSON list of ids to remove")
    g.add_argument("--out", required=True)
    g.set_defaults(fn=cmd_generate)
    return p


def main(argv=None):
    """Runs the CLI.

    Args:
        argv: Argument list, or None for sys.argv.

    Returns:
        The process exit code.
    """
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except TuplesError as e:
        print(f"tuples: error: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
