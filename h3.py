"""Candidate held-out block analysis pending pilot review. Only whole seeds are exchangeable."""

from itertools import product

from budget import SEEDS, WIDTHS
from ledger import POOLS
from transfer import BLOCK

ARMS = (("wipe", "hard"), ("wipe", "soft"), ("grow", "hard"), ("grow", "soft"))
TRACKS = ("A", "B")
INDEX = tuple(WIDTHS.index(POOLS[t] + 1) for t in TRACKS)
ALPHA = 0.05
SIGNS = tuple(product((-1, 1), repeat=SEEDS))


def comparisons(counts):
    """Last dimensions are track, arm, width, seed. Input is integer hits."""
    import numpy as np

    views, names = [], []
    for i, (track, j) in enumerate(zip(TRACKS, INDEX, strict=True)):
        wh = counts[..., i, 0, :, :]
        for k, width in enumerate(WIDTHS):
            if k != j:
                names.append(f"{track}: {WIDTHS[j]} minus {width}")
                views.append(wh[..., j, :] - wh[..., k, :])
    # Twice the local curvature is integral, even with an odd number of hits.
    for i, (track, j) in enumerate(zip(TRACKS, INDEX, strict=True)):
        a = counts[..., i, :, :, :]
        local = 2 * a[..., j, :] - a[..., j - 1, :] - a[..., j + 1, :]
        for control, arm in enumerate(ARMS[1:], 1):
            names.append(f"{track}: local peak gap vs {'/'.join(arm)}")
            views.append(local[..., 0, :] - local[..., control, :])
    return names, np.stack(views, axis=-2)


def exact_tail(values):
    """Inclusive one-sided paired sign test for integral hit-count contrasts.

    A sign assignment is at least as favorable as the observed sum when the
    magnitude assigned negative signs does not exceed its observed value.
    Count those assignments by direct convolution. Zeros cancel exactly.
    """
    import numpy as np

    x = np.asarray(values)
    if (
        x.ndim != 1
        or x.dtype.kind not in "iu"
        or not 1 <= len(x) <= 30
        or (x < -4 * BLOCK).any()
        or (x > 4 * BLOCK).any()
    ):
        raise ValueError("expected up to 30 bounded integral contrasts")
    x = x.astype(np.int64)
    weights = np.abs(x[x != 0])
    maximum = int(-x[x < 0].sum())
    if maximum == 0:
        return 1 / (2 ** len(weights))
    if maximum == weights.sum():
        return 1.0
    hist = np.zeros(maximum + 1, dtype=np.int64)
    hist[0] = 1
    for w in weights:
        if w <= maximum:
            hist[w:] += hist[:-w]
    return int(hist.sum()) / (2 ** len(weights))


def tails(x):
    """Exact inclusive upper tails for a paired seed-wise sign-flip test."""
    import numpy as np

    if x.shape[-1] != SEEDS:
        return np.apply_along_axis(exact_tail, -1, x)
    # Single precision is exact for these small integer counts and sums.
    signs = np.asarray(SIGNS, dtype=np.float32).T
    z = np.asarray(x, dtype=np.float32)
    score = z.sum(axis=-1)
    out = np.empty(score.shape)
    # Bound the work buffer for the simulation.
    for start in range(0, score.size, 2048):
        a = z.reshape(-1, SEEDS)[start : start + 2048]
        out.reshape(-1)[start : start + 2048] = (
            a @ signs >= a.sum(axis=-1, keepdims=True)
        ).mean(axis=-1)
    return out


def evaluate(held, seed_count=SEEDS):
    """Require every alternative, on both tracks. Never select a width from the data."""
    import numpy as np

    data = np.array(
        [[[held[t, m, g, k] for k in WIDTHS] for m, g in ARMS] for t in TRACKS]
    )
    if (
        data.shape != (2, 4, 8, seed_count)
        or data.dtype.kind not in "iu"
        or data.min() < 0
        or data.max() > BLOCK
    ):
        raise ValueError("expected all paired held-out hit counts")
    keys, ds = comparisons(data.astype(np.int32))
    p = tails(ds)
    critical = 2 * (len(WIDTHS) - 1)
    results = {}
    for n, key in enumerate(keys):
        gap = ds[n] / (BLOCK if n < critical else 2 * BLOCK)
        results[key] = dict(
            difference=float(gap.mean()),
            by_seed=gap.tolist(),
            positive_seeds=int((gap > 0).sum()),
            upper_tail=float(p[n]),
        )
    return dict(
        periods=BLOCK,
        seed_pairs=seed_count,
        status="Candidate diagnostics only. Await post-pilot decision.",
        alpha=ALPHA,
        peak_conjunction_p=float(p[:critical].max()),
        interaction_conjunction_p=float(p[critical:].max()),
        joint_conjunction_p=float(p.max()),
        comparisons=results,
        caveat="Directional peak and attenuation tests do not prove control effects are zero.",
    )
