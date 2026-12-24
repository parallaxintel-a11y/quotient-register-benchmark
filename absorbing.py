"""Offline power sensitivity with persistent first errors. No model data or final H3 lock."""

from pathlib import Path
from math import sqrt
import json
import argparse

from h3 import comparisons, ALPHA, ARMS
from h3 import INDEX
from budget import WIDTHS, PERIODS
from transfer import BLOCK, FIRST
from stages import CANDIDATES

REPS = 4000
SEED = 24122617
# Public, illustrative task-specific survival. Both wiped arms share the
# discontinuity at d. Only the growing arms have a flat curve over all widths.
GAPS = (0.10, 0.20, 0.30)
CASES = (
    ("ten_point", 0.10, 1.0),
    ("twenty_point", 0.20, 1.0),
    ("thirty_point", 0.30, 1.0),
    ("late_hazard_x3", 0.20, 3.0),
    ("no_advantage", 0.0, 1.0),
    ("one_tie", 0.20, 1.0),
    ("shared_peaks", 0.20, 1.0),
)


def profile(peaks, gap, wide=None):
    """Model a shared threshold. Preserve any independent k=24 estimates."""
    import numpy as np

    if len(peaks) != 2 or any(not 0 <= gap <= p < 1 for p in peaks):
        raise ValueError("terminal survival cannot support the specified gap")
    if wide is not None and (len(wide) != 2 or any(not 0 <= p < 1 for p in wide)):
        raise ValueError("invalid k=24 anchor")
    p = np.full((2, 4, len(WIDTHS)), 0.50)
    for i, j in enumerate(INDEX):
        p[i, :2, :j] = 0
        p[i, :2, j:] = peaks[i]
        p[i, 0, j + 1 :] = peaks[i] - gap
        if wide is not None:
            p[i, 0, -1] = wide[i]
    return p


def first_loss_hits(p200, uniforms, late_multiplier=1.0):
    """One survival uniform per trajectory. Once lost, accuracy cannot return."""
    import numpy as np

    # A constant integrated hazard within each of two segments. Total over 200
    # periods is -log(p200), independent of the split between early and late.
    if (
        late_multiplier <= 0
        or not np.all((p200 >= 0) & (p200 < 1))
        or not np.all((uniforms >= 0) & (uniforms < 1))
    ):
        raise ValueError("need positive hazard and probabilities in [0,1)")
    early = FIRST - 1
    cumulative_units = early + late_multiplier * BLOCK
    # A structural zero is lost by the first held-out period.
    lifetime = (
        -np.log1p(-uniforms)
        * cumulative_units
        / (-np.log(np.where(p200 == 0, 0.50, p200)))
    )
    lifetime = np.where(p200 == 0, 0, lifetime)
    return np.clip(np.floor((lifetime - early) / late_multiplier), 0, BLOCK).astype(
        np.int16
    )


def detections(counts):
    """Short circuit the same 14 location and six control tests at 0.05."""
    from h3 import exact_tail

    _, ds = comparisons(counts)
    # All cases must pass. Try likely bottlenecks first for speed.
    order = (2, 11, 1, 10, 3, 12, 0, 4, 5, 6, 7, 8, 9, 13)
    assert sorted(order) == list(range(14))
    loc = both = 0
    for row in ds:

        def passes(j):
            x = row[j]
            return x.sum() > 0 and exact_tail(x) <= ALPHA

        if all(passes(i) for i in order):
            loc += 1
            if all(passes(i) for i in range(14, 20)):
                both += 1
    return loc, both


def simulate(n=REPS):
    import numpy as np

    if type(n) is not int or n < 1:
        raise ValueError("positive replication count required")
    out = dict(
        synthetic=True,
        model_calls=0,
        locked=False,
        seed=SEED,
        trials=n,
        widths=WIDTHS,
        arms=ARMS,
        periods=PERIODS,
        block=BLOCK,
        description="Absorbing first error in all arms, paired nested samples. Candidate tests only.",
        rows=[],
    )
    for case, gap, scale in CASES:
        # Common random numbers across scenarios and nested seed counts.
        rng = np.random.default_rng(SEED)
        probs = profile((0.70, 0.54), gap)
        if case == "one_tie":
            probs[0, 0, -1] = probs[0, 0, INDEX[0]]
        if case == "shared_peaks":
            probs[:, 1, :] = probs[:, 0, :]
        totals = {k: np.zeros(4, dtype=int) for k in CANDIDATES}
        for start in range(0, n, 100):
            b = min(n - start, 100)
            u = rng.uniform(-0.08, 0.08, size=(b, 1, 1, 1, 30))
            p = probs[None, ..., None]
            conditional = p + u * (2 * np.minimum(p, 1 - p))
            hits = first_loss_hits(conditional, rng.random(conditional.shape), scale)
            for k in CANDIDATES:
                cells = hits[..., :k]
                totals[k] += (
                    *detections(cells),
                    *detections((cells == BLOCK).astype(np.int16)),
                )

        def summary(c):
            f = float(c) / n
            return dict(count=int(c), fraction=f, mcse=round(sqrt(f * (1 - f) / n), 6))

        labels = (
            "block_location",
            "block_joint",
            "terminal_location",
            "terminal_joint",
        )
        out["rows"].append(
            dict(
                case=case,
                terminal_survival=probs.tolist(),
                late_hazard_multiplier=scale,
                estimates={
                    str(k): dict(zip(labels, map(summary, x), strict=True))
                    for k, x in totals.items()
                },
            )
        )
        print(case, [[int(v) for v in x] for x in totals.values()], flush=True)
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reps", type=int, default=REPS)
    args = cli.parse_args()
    data = simulate(args.reps)
    with args.output.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
