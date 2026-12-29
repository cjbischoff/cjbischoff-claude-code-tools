"""Tests for cluster.py: TF-IDF, k-means, power-iteration PCA, and the initial sample."""

import math
import random
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "error-discovery" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import cluster  # noqa: E402

HOSTILE_RECORDS = 5000  # spec section 9: 5,000 records of 200 tokens, k = 10
HOSTILE_TOKENS = 200
HOSTILE_LIMIT_S = 60  # spec section 9: 60 s limit, not 10
HOSTILE_VOCAB = 3000  # chosen: more distinct words than the 2,000-term cap


def group_records(per_group=15, groups=2, seed=0):
    """Records from `groups` disjoint word pools, so each pool is one natural cluster."""
    rng = random.Random(seed)
    records = []
    for g in range(groups):
        pool = [f"g{g}w{i}" for i in range(12)]
        for j in range(per_group):
            words = [rng.choice(pool) for _ in range(30)]
            records.append({"id": f"r{g}-{j}", "text": " ".join(words)})
    return records


def random_records(n, tokens=40, vocab=300, seed=1):
    rng = random.Random(seed)
    words = [f"w{i}" for i in range(vocab)]
    return [
        {"id": f"r{i}", "text": " ".join(rng.choice(words) for _ in range(tokens))}
        for i in range(n)
    ]


# --- k-means ----------------------------------------------------------------


def test_same_seed_same_labels():
    records = random_records(120)
    a = cluster.cluster(records, k=6, seed=7)
    b = cluster.cluster(records, k=6, seed=7)
    assert a["labels"] == b["labels"]
    assert a["nearest"] == b["nearest"]


def test_separated_groups_split_in_two():
    records = group_records(per_group=15, groups=2)
    labels = cluster.cluster(records, k=2, seed=0)["labels"]
    assert len(set(labels[:15])) == 1 and len(set(labels[15:])) == 1
    assert labels[0] != labels[15]


def test_k_larger_than_n_is_clamped():
    records = [{"id": str(i), "text": f"word{i} common"} for i in range(3)]
    out = cluster.cluster(records, k=8, seed=0)
    assert len(out["nearest"]) == 3
    assert sorted(out["labels"]) == [0, 1, 2]


def test_result_shape_and_alignment():
    records = random_records(80)
    out = cluster.cluster(records, k=5, seed=3)
    assert len(out["labels"]) == len(out["coords"]) == 80
    assert len(out["nearest"]) == 5
    flat = [i for members in out["nearest"] for i in members]
    assert sorted(flat) == list(range(80))  # every record in exactly one list
    for c, members in enumerate(out["nearest"]):
        assert all(out["labels"][i] == c for i in members)


def test_nearest_is_ordered_by_distance_to_centroid():
    records = group_records(per_group=20, groups=3)
    out = cluster.cluster(records, k=3, seed=0)
    vecs, dim = cluster.featurize(records)
    for c, members in enumerate(out["nearest"]):
        center = [0.0] * dim
        for i in members:
            for ix, w in zip(vecs[i].idx, vecs[i].w):
                center[ix] += w / len(members)
        dists = [
            sum((x - y) ** 2 for x, y in zip(cluster.dense(vecs[i], dim), center)) for i in members
        ]
        assert dists == sorted(dists)


def test_empty_and_single_record():
    assert cluster.cluster([], k=8) == {"labels": [], "coords": [], "nearest": []}
    one = cluster.cluster([{"id": "a", "text": "hello"}], k=8)
    assert one["labels"] == [0] and one["coords"] == [[0.0, 0.0]] and one["nearest"] == [[0]]


def test_identical_records_do_not_hang():
    records = [{"id": str(i), "text": "same text here"} for i in range(60)]
    out = cluster.cluster(records, k=5, seed=0)
    assert len(out["labels"]) == 60
    assert all(c == [0.0, 0.0] for c in out["coords"])


def test_more_than_max_cluster_fits_on_a_sample_and_labels_all():
    records = random_records(2001, tokens=8, vocab=60)
    out = cluster.cluster(records, k=4, seed=0)  # default max_cluster is 2000
    assert len(out["labels"]) == 2001
    assert set(out["labels"]) <= set(range(4))
    out2 = cluster.cluster(records, k=4, seed=0, max_cluster=100)
    assert len(out2["labels"]) == 2001
    assert out2["labels"] == cluster.cluster(records, k=4, seed=0, max_cluster=100)["labels"]


# --- PCA --------------------------------------------------------------------


def test_pca_twice_gives_identical_coordinates():
    records = random_records(100)
    a = cluster.cluster(records, k=4, seed=5)["coords"]
    b = cluster.cluster(records, k=4, seed=5)["coords"]
    assert a == b


def test_coords_are_scaled_to_unit_square():
    coords = cluster.cluster(random_records(100), k=4, seed=0)["coords"]
    xs, ys = [c[0] for c in coords], [c[1] for c in coords]
    assert max(map(abs, xs)) == 1.0 and max(map(abs, ys)) == 1.0
    assert all(-1.0 <= v <= 1.0 for v in xs + ys)


def test_pca_sign_rule_largest_entry_positive():
    vecs, dim = cluster.featurize(random_records(60))
    mean, comps = cluster.fit_pca(vecs, dim, random.Random(0))
    assert len(mean) == dim and len(comps) == 2
    for v in comps:
        top = max(range(dim), key=lambda i: abs(v[i]))
        assert v[top] > 0


def test_pca_rank_one_puts_second_component_at_zero():
    # Same text everywhere, so only `steps` varies: the centered data has rank 1.
    records = [{"id": str(i), "text": "same words", "steps": i} for i in range(30)]
    out = cluster.cluster(records, k=3, seed=0)
    assert all(c[1] == 0.0 for c in out["coords"])
    assert any(c[0] != 0.0 for c in out["coords"])


def test_two_records_use_index_for_x_and_zero_for_y():
    out = cluster.cluster([{"id": "a", "text": "x"}, {"id": "b", "text": "y"}], k=8)
    assert out["coords"] == [[-1.0, 0.0], [1.0, 0.0]]


# --- features ---------------------------------------------------------------


def test_structure_features_never_exceed_half_norm():
    rng = random.Random(0)
    records = [
        {
            "id": str(i),
            "text": "x" * rng.randint(1, 500),
            "steps": rng.randint(0, 50),
            "tool_calls": rng.randint(0, 20),
        }
        for i in range(100)
    ]
    vecs, dim = cluster.featurize(records)
    struct_dims = set(range(dim - cluster.STRUCT_DIMS, dim))
    for v in vecs:
        norm = math.sqrt(sum(w * w for ix, w in zip(v.idx, v.w) if ix in struct_dims))
        assert norm <= cluster.STRUCT_WEIGHT + 1e-12


def test_text_block_is_unit_norm_and_vocab_is_capped():
    rng = random.Random(0)
    records = [
        {"id": str(i), "text": " ".join(f"t{rng.randrange(5000)}" for _ in range(30))}
        for i in range(50)
    ]
    vecs, dim = cluster.featurize(records)
    assert dim <= cluster.VOCAB_CAP + cluster.STRUCT_DIMS
    text_dims = dim - cluster.STRUCT_DIMS
    for v in vecs:
        norm = math.sqrt(sum(w * w for ix, w in zip(v.idx, v.w) if ix < text_dims))
        assert abs(norm - 1.0) < 1e-9


def test_stop_words_are_dropped():
    vecs, dim = cluster.featurize(
        [{"id": "a", "text": "the and of zebra"}, {"id": "b", "text": "q"}]
    )
    assert dim == 2 + cluster.STRUCT_DIMS  # only "zebra" and "q"


def test_missing_and_odd_numeric_fields_are_zero():
    records = [
        {"id": "a", "text": "x", "steps": None, "tool_calls": "many"},
        {"id": "b", "text": "y", "steps": 4},
    ]
    cluster.cluster(records, k=2)


# --- initial sample ---------------------------------------------------------


def test_initial_sample_small_n_selects_everything():
    records = random_records(50)
    out = cluster.cluster(records, k=4)
    assert cluster.initial_sample(records, out) == list(range(50))


def test_initial_sample_default_split_13_reps_7_random():
    records = random_records(200)
    out = cluster.cluster(records, k=8, seed=0)
    reps, rand = cluster.initial_sample_parts(records, out, initial=20, seed=0)
    assert len(reps) == 13 and len(rand) == 7
    picked = cluster.initial_sample(records, out, initial=20, seed=0)
    assert picked == reps + rand
    assert len(set(picked)) == 20
    # Representatives: nearest of each cluster first, then second nearest.
    first_round = [m[0] for m in out["nearest"]]
    assert reps[:8] == first_round
    assert reps[8:] == [m[1] for m in out["nearest"]][:5]


def test_initial_sample_k3_gives_6_reps_and_14_random():
    records = random_records(200)
    out = cluster.cluster(records, k=3, seed=0)
    reps, rand = cluster.initial_sample_parts(records, out, initial=20, seed=0)
    assert len(reps) == 6 and len(rand) == 14
    assert len(set(reps + rand)) == 20


def test_initial_sample_is_deterministic():
    records = random_records(200)
    out = cluster.cluster(records, k=8, seed=0)
    assert cluster.initial_sample(records, out, seed=4) == cluster.initial_sample(
        records, out, seed=4
    )


def test_initial_sample_initial_larger_than_n_is_clamped():
    records = random_records(60)
    out = cluster.cluster(records, k=8, seed=0)
    picked = cluster.initial_sample(records, out, initial=500)
    assert sorted(picked) == list(range(60))


# --- hostile input (spec section 9) -----------------------------------------


def test_hostile_5000_records_k10_under_limit():
    rng = random.Random(2)
    words = [f"w{i}" for i in range(HOSTILE_VOCAB)]
    records = [
        {"id": f"r{i}", "text": " ".join(rng.choice(words) for _ in range(HOSTILE_TOKENS))}
        for i in range(HOSTILE_RECORDS)
    ]
    start = time.monotonic()
    out = cluster.cluster(records, k=10, seed=0)
    cluster.initial_sample(records, out)
    elapsed = time.monotonic() - start
    assert elapsed < HOSTILE_LIMIT_S, elapsed
    assert len(out["labels"]) == HOSTILE_RECORDS
