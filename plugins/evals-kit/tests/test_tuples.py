"""Tests for skills/generate-synthetic-data/scripts/tuples.py (spec sections 6.3 and 9)."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/generate-synthetic-data/scripts/tuples.py"

# Time bound for the hostile-input test (spec section 9, chosen bound).
HOSTILE_LIMIT_S = 10


def run(*args):
    """Runs tuples.py as a subprocess and returns the CompletedProcess."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True
    )


def dims_file(tmp_path, counts, name="dimensions.json"):
    """Writes a dimensions file with len(counts) dimensions of the given sizes."""
    doc = {
        "schema_version": 1,
        "dimensions": [
            {"name": f"d{i}", "values": [f"v{i}_{j}" for j in range(n)]}
            for i, n in enumerate(counts)
        ],
    }
    path = tmp_path / name
    path.write_text(json.dumps(doc))
    return path


def lines(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines()]


def ids_of(path):
    return [x["tuple_id"] for x in lines(path)]


def gen(tmp_path, dims, *extra, n=100, out="t.jsonl"):
    return run("generate", dims, "--n", n, "--out", tmp_path / out, *extra)


def test_count_3x3x3_is_27(tmp_path):
    r = run("count", dims_file(tmp_path, [3, 3, 3]))
    assert r.returncode == 0 and r.stdout.strip() == "27"


def test_count_is_exact_for_huge_product(tmp_path):
    r = run("count", dims_file(tmp_path, [100] * 10))
    assert r.stdout.strip() == str(10**20)


def test_generate_more_than_size_emits_all(tmp_path):
    dims = dims_file(tmp_path, [3, 3, 3])
    assert gen(tmp_path, dims).returncode == 0
    assert ids_of(tmp_path / "t.jsonl") == [f"t-{i}" for i in range(27)]


def test_mixed_radix_first_dimension_is_most_significant(tmp_path):
    dims = dims_file(tmp_path, [2, 3, 4])
    gen(tmp_path, dims)
    rows = {x["tuple_id"]: x["values"] for x in lines(tmp_path / "t.jsonl")}
    assert rows["t-0"] == {"d0": "v0_0", "d1": "v1_0", "d2": "v2_0"}
    assert rows["t-1"] == {"d0": "v0_0", "d1": "v1_0", "d2": "v2_1"}
    assert rows["t-4"] == {"d0": "v0_0", "d1": "v1_1", "d2": "v2_0"}
    assert rows["t-12"] == {"d0": "v0_1", "d1": "v1_0", "d2": "v2_0"}
    assert rows["t-23"] == {"d0": "v0_1", "d1": "v1_2", "d2": "v2_3"}


def test_sample_is_sorted_unique_and_sized(tmp_path):
    dims = dims_file(tmp_path, [10, 10, 10])
    assert gen(tmp_path, dims, n=40).returncode == 0
    idx = [int(i[2:]) for i in ids_of(tmp_path / "t.jsonl")]
    assert len(idx) == 40 and idx == sorted(set(idx)) and max(idx) < 1000


def test_same_seed_same_ids_other_seed_differs(tmp_path):
    dims = dims_file(tmp_path, [10, 10, 10])
    gen(tmp_path, dims, "--seed", 3, n=30, out="a.jsonl")
    gen(tmp_path, dims, "--seed", 3, n=30, out="b.jsonl")
    gen(tmp_path, dims, "--seed", 4, n=30, out="c.jsonl")
    a, b, c = (ids_of(tmp_path / f"{x}.jsonl") for x in "abc")
    assert a == b and a != c


def test_exclude_tuples_file_and_prune_ids_never_appear(tmp_path):
    dims = dims_file(tmp_path, [10, 10, 10])
    gen(tmp_path, dims, n=100, out="used.jsonl")
    used = set(ids_of(tmp_path / "used.jsonl"))
    prune = tmp_path / "prune.json"
    pruned = {f"t-{i}" for i in range(200, 400)}
    prune.write_text(json.dumps(sorted(pruned)))
    r = gen(tmp_path, dims, "--exclude", tmp_path / "used.jsonl", "--prune", prune, n=500)
    assert r.returncode == 0, r.stderr
    got = set(ids_of(tmp_path / "t.jsonl"))
    assert len(got) == 500 and not got & used and not got & pruned


def test_exclude_accepts_json_list_of_ids(tmp_path):
    dims = dims_file(tmp_path, [3, 3, 3])
    ex = tmp_path / "ex.json"
    ex.write_text(json.dumps(["t-0", "t-1", "t-26"]))
    assert gen(tmp_path, dims, "--exclude", ex).returncode == 0
    got = ids_of(tmp_path / "t.jsonl")
    assert len(got) == 24 and not {"t-0", "t-1", "t-26"} & set(got)


def test_exclude_id_outside_product_is_ignored(tmp_path):
    dims = dims_file(tmp_path, [3, 3, 3])
    ex = tmp_path / "ex.json"
    ex.write_text(json.dumps(["t-999"]))
    assert gen(tmp_path, dims, "--exclude", ex).returncode == 0
    assert len(ids_of(tmp_path / "t.jsonl")) == 27


def test_malformed_exclude_id_exit_1(tmp_path):
    dims = dims_file(tmp_path, [3, 3, 3])
    ex = tmp_path / "ex.json"
    ex.write_text(json.dumps(["not-an-id"]))
    assert gen(tmp_path, dims, "--exclude", ex).returncode == 1


def test_nothing_left_exit_3(tmp_path):
    dims = dims_file(tmp_path, [3, 3, 3])
    prune = tmp_path / "prune.json"
    prune.write_text(json.dumps([f"t-{i}" for i in range(27)]))
    r = gen(tmp_path, dims, "--prune", prune)
    assert r.returncode == 3 and r.stderr.count("\n") == 1


def test_product_1e10_draws_100_within_time_limit(tmp_path):
    dims = dims_file(tmp_path, [10] * 10)
    start = time.perf_counter()
    r = gen(tmp_path, dims, n=100)
    assert r.returncode == 0, r.stderr
    assert time.perf_counter() - start < HOSTILE_LIMIT_S
    assert len(ids_of(tmp_path / "t.jsonl")) == 100


def test_product_above_ssize_max_still_draws(tmp_path):
    dims = dims_file(tmp_path, [100] * 10)  # 10^20 does not fit in a C ssize_t
    assert gen(tmp_path, dims, n=50).returncode == 0
    assert len(set(ids_of(tmp_path / "t.jsonl"))) == 50


def bad_dims(tmp_path, doc):
    path = tmp_path / "bad.json"
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
    return path


@pytest.mark.parametrize(
    "doc",
    [
        {"dimensions": [{"name": "a", "values": ["x"]}, {"name": "a", "values": ["y"]}]},
        {"dimensions": [{"name": "a", "values": []}]},
        {"dimensions": [{"name": "a", "values": ["x", "x"]}]},
        {"dimensions": [{"name": "a", "values": [1, 2]}]},
        {"dimensions": []},
        {"dimensions": [{"name": "", "values": ["x"]}]},
        {"schema_version": 2, "dimensions": [{"name": "a", "values": ["x"]}]},
        {"nodims": 1},
        "{not json",
    ],
)
def test_bad_dimensions_file_exit_1(tmp_path, doc):
    path = bad_dims(tmp_path, doc)
    assert run("count", path).returncode == 1
    r = gen(tmp_path, path)
    assert r.returncode == 1 and r.stderr.count("\n") == 1


def test_missing_dimensions_file_exit_1(tmp_path):
    assert run("count", tmp_path / "nope.json").returncode == 1


def test_usage_errors_exit_2(tmp_path):
    dims = dims_file(tmp_path, [3, 3, 3])
    assert run().returncode == 2
    assert run("generate", dims, "--out", tmp_path / "t.jsonl").returncode == 2  # no --n
    assert gen(tmp_path, dims, n=0).returncode == 2
