"""Cluster traces with TF-IDF, k-means, and power-iteration PCA. Pure stdlib.

The review app uses the result for three things: a 2-D map, cluster ids, and the first
sample of traces to read (``initial_sample``). Embeddings are out of scope because they
need a paid provider call.

Pipeline (spec section 6.2, "Clustering"):

1. Features: lowercase ``[a-z0-9]+`` tokens, stop words dropped, vocabulary capped at the
   ``VOCAB_CAP`` highest-document-frequency terms, TF-IDF weights, L2 normalized. Three
   structure features (text length, step count, tool-call count) are min-max scaled and
   weighted so their L2 norm is at most ``STRUCT_WEIGHT``.
2. K-means: k-means++ start, Lloyd passes until labels stop changing or ``KMEANS_PASSES``.
   At most ``max_cluster`` records are fitted. The rest go to the nearest centroid.
3. PCA: two components by power iteration on the implicitly centered covariance. Records
   outside the fit sample are projected on the fitted components.
"""

import math
import random
import re
from bisect import bisect_left
from collections import Counter
from itertools import accumulate
from operator import itemgetter, mul

# Common English words that carry no failure signal. Kept short on purpose.
STOP_WORDS = frozenset(
    "a an and are as at be but by for from has have he i in is it its of on or that the "
    "their then there these this to was were will with you your not no if so we they".split()
)

# Vocabulary cap: the most frequent terms by document frequency (spec: chosen cap).
VOCAB_CAP = 2000

# Structure features: length, step count, tool-call count.
STRUCT_DIMS = 3

# Scale of the structure block. Its L2 norm is at most this, against 1.0 for the text block,
# so structure cannot dominate TF-IDF (spec: chosen value).
STRUCT_WEIGHT = 0.5

# Lloyd iteration cap (spec: chosen).
KMEANS_PASSES = 50

# Power-iteration cap per PCA component (spec: chosen).
PCA_PASSES = 100

# Power iteration stops when the unit vector moves less than this (L2 distance).
PCA_TOLERANCE = 1e-9

# A component whose eigenvalue is below this fraction of the total variance is zero.
# Stops float noise on a rank-deficient corpus from being scaled up to the full range.
PCA_ZERO_FRACTION = 1e-9

# Number of principal components for the map.
PCA_COMPONENTS = 2

# At or below this many records, the initial sample is every record (spec: N at most 50).
SMALL_N = 50

# Share of the initial sample taken as cluster representatives (midpoint of 60 to 70%).
REPRESENTATIVE_SHARE = 0.65

# Representatives are taken in rounds: nearest of every cluster, then second nearest.
REPRESENTATIVE_ROUNDS = 2

# Coordinates are rounded to this many decimals in the JSON result.
COORD_DECIMALS = 6

_TOKEN = re.compile(r"[a-z0-9]+")


class Vec:
    """A sparse feature vector with a precomputed fast gather.

    Attributes:
        idx: Ascending feature indices. Never empty (structure features are always present).
        w: Weights aligned with ``idx``.
        getter: ``itemgetter`` over ``idx``, so a dot with a dense vector runs in C.
        sq: Squared L2 norm.
    """

    __slots__ = ("idx", "w", "getter", "sq")

    def __init__(self, idx, w):
        self.idx = tuple(idx)
        self.w = tuple(w)
        self.getter = itemgetter(*self.idx)  # idx always has 3+ items, so this is a tuple
        self.sq = sum(x * x for x in self.w)

    def dot(self, dense: list) -> float:
        """Return the dot product with a dense vector."""
        return sum(map(mul, self.w, self.getter(dense)))


def dense(vec: Vec, dim: int) -> list:
    """Expand a sparse vector.

    Args:
        vec: The sparse vector.
        dim: Length of the dense vector.

    Returns:
        A list of ``dim`` floats.
    """
    out = [0.0] * dim
    for ix, w in zip(vec.idx, vec.w):
        out[ix] = w
    return out


def _number(value) -> float:
    """Return ``value`` as a float, or 0.0 when it is missing or not numeric."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value)


def featurize(records: list[dict]) -> tuple[list[Vec], int]:
    """Build TF-IDF plus structure features.

    Args:
        records: Dicts with ``text`` and optional numeric ``steps`` and ``tool_calls``.

    Returns:
        ``(vectors, dim)``. The last ``STRUCT_DIMS`` dimensions are the structure block.
    """
    n = len(records)
    docs = [
        Counter(t for t in _TOKEN.findall(str(r.get("text", "")).lower()) if t not in STOP_WORDS)
        for r in records
    ]
    df = Counter()
    for doc in docs:
        df.update(doc.keys())
    # Highest document frequency first. Ties break alphabetically so the result is stable.
    vocab = {
        t: i
        for i, (t, _) in enumerate(sorted(df.items(), key=lambda kv: (-kv[1], kv[0]))[:VOCAB_CAP])
    }
    idf = {t: math.log((1 + n) / (1 + df[t])) + 1.0 for t in vocab}
    dim = len(vocab) + STRUCT_DIMS

    raw = [
        (float(len(str(r.get("text", "")))), _number(r.get("steps")), _number(r.get("tool_calls")))
        for r in records
    ]
    lows = [min(col) for col in zip(*raw)] if raw else []
    highs = [max(col) for col in zip(*raw)] if raw else []
    scale = STRUCT_WEIGHT / math.sqrt(STRUCT_DIMS)

    vecs = []
    for doc, row in zip(docs, raw):
        terms = sorted(
            (vocab[t], (1.0 + math.log(c)) * idf[t]) for t, c in doc.items() if t in vocab
        )
        norm = math.sqrt(sum(w * w for _, w in terms))
        idx = [i for i, _ in terms]
        weights = [w / norm for _, w in terms] if norm else []
        for d, (value, lo, hi) in enumerate(zip(row, lows, highs)):
            idx.append(len(vocab) + d)
            weights.append((value - lo) / (hi - lo) * scale if hi > lo else 0.0)
        vecs.append(Vec(idx, weights))
    return vecs, dim


def _dist2(vec: Vec, center: list, center_sq: float) -> float:
    """Squared Euclidean distance from a sparse vector to a dense center."""
    return max(vec.sq - 2.0 * vec.dot(center) + center_sq, 0.0)


def _assign(vecs: list[Vec], centers: list[list]) -> tuple[list[int], list[float]]:
    """Assign every vector to its nearest center. Ties go to the lowest index."""
    sqs = [sum(x * x for x in c) for c in centers]
    labels, dists = [], []
    for v in vecs:
        best, best_d = 0, _dist2(v, centers[0], sqs[0])
        for c in range(1, len(centers)):
            d = _dist2(v, centers[c], sqs[c])
            if d < best_d:
                best, best_d = c, d
        labels.append(best)
        dists.append(best_d)
    return labels, dists


def _init_centers(vecs: list[Vec], k: int, dim: int, rng: random.Random) -> list[list]:
    """Choose k starting centers with k-means++ (distance-squared weighted)."""
    n = len(vecs)
    first = rng.randrange(n)
    centers = [dense(vecs[first], dim)]
    min_d = [_dist2(v, centers[0], vecs[first].sq) for v in vecs]
    while len(centers) < k:
        total = sum(min_d)
        if total <= 0.0:  # every point already sits on a center
            pick = rng.randrange(n)
        else:
            pick = min(bisect_left(list(accumulate(min_d)), rng.random() * total), n - 1)
        center = dense(vecs[pick], dim)
        centers.append(center)
        sq = vecs[pick].sq
        min_d = [min(d, _dist2(v, center, sq)) for d, v in zip(min_d, vecs)]
    return centers


def _update_centers(vecs: list[Vec], labels: list[int], centers: list[list], dim: int) -> None:
    """Move each non-empty center to the mean of its members, in place."""
    sums = [[0.0] * dim for _ in centers]
    counts = [0] * len(centers)
    for v, c in zip(vecs, labels):
        acc = sums[c]
        counts[c] += 1
        for ix, w in zip(v.idx, v.w):
            acc[ix] += w
    for c, acc in enumerate(sums):
        if counts[c]:
            centers[c] = [x / counts[c] for x in acc]


def _kmeans(vecs: list[Vec], k: int, dim: int, rng: random.Random) -> list[list]:
    """Fit k centers on ``vecs``.

    Empty clusters are re-seeded from the farthest point of a cluster that has more than one
    member. When every point sits on its center the cluster stays empty, which avoids label
    churn on duplicate records.
    """
    centers = _init_centers(vecs, k, dim, rng)
    labels: list[int] = []
    for _ in range(KMEANS_PASSES):
        new_labels, dists = _assign(vecs, centers)
        counts = Counter(new_labels)
        for c in range(k):
            if counts[c]:
                continue
            far = max(
                (i for i in range(len(vecs)) if counts[new_labels[i]] > 1),
                key=lambda i: dists[i],
                default=None,
            )
            if far is None or dists[far] <= 0.0:
                break
            counts[new_labels[far]] -= 1
            new_labels[far] = c
            counts[c] = 1
            dists[far] = 0.0
        if new_labels == labels:
            break
        labels = new_labels
        _update_centers(vecs, labels, centers, dim)
    return centers


def _cov_apply(vecs: list[Vec], mean: list, v: list) -> list:
    """Return ``Xc^T (Xc v)`` where ``Xc`` is the mean-centered matrix, without forming it."""
    mv = sum(map(mul, mean, v))
    u = [x.dot(v) - mv for x in vecs]
    su = sum(u)
    out = [0.0] * len(v)
    for x, ui in zip(vecs, u):
        for ix, w in zip(x.idx, x.w):
            out[ix] += w * ui
    return [o - m * su for o, m in zip(out, mean)]


def _norm(v: list) -> float:
    return math.sqrt(sum(x * x for x in v))


def fit_pca(vecs: list[Vec], dim: int, rng: random.Random) -> tuple[list, list[list]]:
    """Fit the top two principal components by power iteration.

    Args:
        vecs: The fit sample.
        dim: Feature dimension.
        rng: Seeded RNG for the start vectors.

    Returns:
        ``(mean, components)``. ``components`` holds two unit vectors. A degenerate
        component (variance below ``PCA_ZERO_FRACTION`` of the total) is all zeros. Each
        non-zero component has its largest absolute entry positive.
    """
    n = len(vecs)
    mean = [0.0] * dim
    for x in vecs:
        for ix, w in zip(x.idx, x.w):
            mean[ix] += w / n
    total = sum(x.sq for x in vecs) - n * sum(m * m for m in mean)  # trace of the covariance
    floor = max(total, 0.0) * PCA_ZERO_FRACTION
    comps: list[list] = []
    for _ in range(PCA_COMPONENTS):
        v = [rng.gauss(0.0, 1.0) for _ in range(dim)]
        found = True
        for _ in range(PCA_PASSES):
            for prev in comps:  # deflation: stay orthogonal to earlier components
                proj = sum(map(mul, v, prev))
                v = [a - proj * b for a, b in zip(v, prev)]
            size = _norm(v)
            if size == 0.0:
                found = False
                break
            v = [a / size for a in v]
            w = _cov_apply(vecs, mean, v)
            eig = _norm(w)
            if eig <= floor or eig == 0.0:
                found = False
                break
            nxt = [a / eig for a in w]
            moved = _norm([a - b for a, b in zip(nxt, v)])
            v = nxt
            if moved < PCA_TOLERANCE:
                break
        if not found:
            comps.append([0.0] * dim)
            continue
        top = max(range(dim), key=lambda i: abs(v[i]))  # first of equal maxima
        comps.append([-a for a in v] if v[top] < 0 else v)
    return mean, comps


def _project(vecs: list[Vec], mean: list, comps: list[list]) -> list[list[float]]:
    """Project vectors on the components and scale each axis to -1..1."""
    offsets = [sum(map(mul, mean, c)) for c in comps]
    cols = [[x.dot(c) - off for x in vecs] for c, off in zip(comps, offsets)]
    scaled = []
    for col in cols:
        top = max((abs(a) for a in col), default=0.0)
        scaled.append([a / top if top > 0.0 else 0.0 for a in col])
    return [[round(x, COORD_DECIMALS), round(y, COORD_DECIMALS)] for x, y in zip(*scaled)]


def cluster(records: list[dict], k: int = 8, seed: int = 0, max_cluster: int = 2000) -> dict:
    """Cluster records and project them to 2-D.

    Args:
        records: Dicts with ``id`` and ``text``, plus optional numeric ``steps`` and
            ``tool_calls``. Length comes from ``text``.
        k: Number of clusters. Clamped to the fit size.
        seed: Seed for the sample, k-means start, and PCA start vectors.
        max_cluster: Fit at most this many records (seeded sample). The rest go to the
            nearest centroid and are projected on the fitted components.

    Returns:
        ``{"labels": [int], "coords": [[x, y]], "nearest": [[int]]}``. ``labels`` and
        ``coords`` align with ``records``. ``coords`` lie in -1..1. ``nearest[c]`` lists the
        record indices of cluster ``c``, closest to the centroid first. A cluster can be
        empty when records are duplicates. With fewer than 3 records, ``x`` is the position
        along -1..1 and ``y`` is 0.

    Example:
        >>> out = cluster([{"id": "a", "text": "x y"}, {"id": "b", "text": "z"}], k=1)
        >>> out["labels"]
        [0, 0]
    """
    n = len(records)
    if n == 0:
        return {"labels": [], "coords": [], "nearest": []}
    rng = random.Random(seed)
    vecs, dim = featurize(records)
    fit_n = min(n, max(max_cluster, 1))
    fit_ids = sorted(rng.sample(range(n), fit_n)) if fit_n < n else list(range(n))
    fit = [vecs[i] for i in fit_ids]
    k = max(1, min(k, fit_n))

    centers = _kmeans(fit, k, dim, rng)
    labels, dists = _assign(vecs, centers)  # every record, against the final centers
    nearest = [[] for _ in range(k)]
    for i in sorted(range(n), key=lambda i: (dists[i], i)):
        nearest[labels[i]].append(i)

    if n < 3:
        coords = [[0.0, 0.0]] if n == 1 else [[-1.0, 0.0], [1.0, 0.0]]
    else:
        mean, comps = fit_pca(fit, dim, rng)
        coords = _project(vecs, mean, comps)
    return {"labels": labels, "coords": coords, "nearest": nearest}


def initial_sample_parts(
    records: list[dict], result: dict, initial: int = 20, seed: int = 0
) -> tuple[list[int], list[int]]:
    """Split the initial sample into cluster representatives and random picks.

    Args:
        records: The same records given to ``cluster``.
        result: Output of ``cluster``.
        initial: Target sample size (midpoint of the upstream 15 to 25).
        seed: Seed for the random picks.

    Returns:
        ``(representatives, random_picks)`` as record indices. With ``SMALL_N`` records or
        fewer, everything is returned as random picks, in index order. Otherwise the quota is
        ``round(0.65 * initial)``. Representatives are the nearest record of each cluster,
        then the second nearest, until the quota is met or ``2k`` are taken. Any shortfall
        becomes random picks from the remaining records. No duplicates.
    """
    n = len(records)
    if n <= SMALL_N:
        return [], list(range(n))
    initial = min(initial, n)
    quota = round(REPRESENTATIVE_SHARE * initial)
    nearest = result["nearest"]
    reps: list[int] = []
    for rank in range(REPRESENTATIVE_ROUNDS):
        for members in nearest:
            if len(reps) < quota and rank < len(members):
                reps.append(members[rank])
    taken = set(reps)
    pool = [i for i in range(n) if i not in taken]
    return reps, random.Random(seed).sample(pool, initial - len(reps))


def initial_sample(
    records: list[dict], result: dict, initial: int = 20, seed: int = 0
) -> list[int]:
    """Choose the first traces to read.

    Args:
        records: The same records given to ``cluster``.
        result: Output of ``cluster``.
        initial: Target sample size.
        seed: Seed for the random picks.

    Returns:
        Record indices: representatives first, then random picks. See
        ``initial_sample_parts`` for the rule.
    """
    reps, picks = initial_sample_parts(records, result, initial, seed)
    return reps + picks
