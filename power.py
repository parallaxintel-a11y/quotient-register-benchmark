"""Design sensitivity under synthetic binary outcomes. No inference engine involved."""

import argparse
import json
import math
from pathlib import Path

from budget import SEEDS, WIDTHS
from h3 import ALPHA, ARMS, INDEX, comparisons, tails
from transfer import BLOCK

RNG_SEED = 24122026
REPS = 4000
BATCH = 100

# Probabilities, in ascending width order. No fitted model or pilot estimates.
TARGET = (
    (0.18, 0.40, 0.70, 0.50, 0.43, 0.36, 0.32, 0.28),
    (0.10, 0.16, 0.21, 0.32, 0.54, 0.34, 0.29, 0.25),
)
CONTROLS = (
    (0.12, 0.20, 0.27, 0.30, 0.33, 0.35, 0.38, 0.40),
    (0.08, 0.11, 0.14, 0.18, 0.21, 0.23, 0.24, 0.25),
)
COMMON = ((0.14, 0.30, 0.45, 0.67, 0.38, 0.31, 0.27, 0.22),) * 2
SCENARIOS = (
    ("task_peaks", 0.0),
    ("task_peaks", 0.60),
    ("task_peaks", 0.95),
    ("task_peaks", 1.0),
    ("small_peak", 0.60),
    ("near_floor", 0.60),
    ("flat", 0.60),
    ("common_peak", 0.60),
    ("monotone", 0.60),
    ("same_in_controls", 0.60),
    ("one_tied_competitor", 0.60),
)


def rates(kind):
    import numpy as np

    baseline = np.array(CONTROLS)
    target = np.array(TARGET)
    if kind == "small_peak":
        target[0, 2] = 0.58
        target[1, 4] = 0.42
    elif kind == "near_floor":
        target *= 0.10
        baseline *= 0.10
    elif kind == "flat":
        target.fill(0.40)
    elif kind == "common_peak":
        target = np.array(COMMON)
    elif kind == "monotone":
        target = baseline.copy()
    elif kind == "same_in_controls":
        baseline = target.copy()
    elif kind == "one_tied_competitor":
        target[0, 3] = target[0, 2]
    elif kind != "task_peaks":
        raise ValueError(kind)
    return np.stack((target, baseline, baseline, baseline), axis=1)


def old_rule(final):
    """Endpoint recovery under the previous strict shape rule. Not a level-alpha test."""
    import numpy as np

    profile = final.sum(axis=-1)
    hit = []
    for t, j in enumerate(INDEX):
        d = np.diff(profile[:, t], axis=-1)
        shape = (d[..., :j] >= 0).all(axis=-1) & (d[..., j:] <= 0).all(axis=-1)
        hit.append(shape & (d[..., j - 1] > 0) & (d[..., j] < 0))
    both = hit[0] & hit[1]
    return both[:, 0] & ~both[:, 1:].any(axis=1)


def comparison_decisions(hits):
    _, gap = comparisons(hits)
    prob = tails(gap)
    return ((prob[:, :14].max(axis=-1) <= ALPHA), (prob.max(axis=-1) <= ALPHA))


def run_case(kind, rho, rng, n, length=BLOCK):
    import numpy as np

    probabilities = rates(kind)
    totals = np.zeros(5, dtype=int)
    for start in range(0, n, BATCH):
        b = min(BATCH, n - start)
        # Shared seed difficulty. Scale both tails to avoid clipping at the boundary.
        delta = rng.uniform(-0.08, 0.08, size=(b, 1, 1, 1, SEEDS))
        p = probabilities[None, ..., None]
        p = p + delta * (2 * np.minimum(p, 1 - p))
        state = rng.random(p.shape) < p
        hits = state.astype(np.int16)
        for _ in range(1, length):
            # Stationary Bernoulli chain conditional on seed and configuration.
            # This transition has lag-one correlation rho, including the frozen case.
            state = rng.random(p.shape) < (rho * state + (1 - rho) * p)
            hits += state
        endpoint = state.astype(np.int16)
        p_end, joint_end = comparison_decisions(endpoint)
        p_block, joint_block = comparison_decisions(hits)
        totals += [
            old_rule(state).sum(),
            p_end.sum(),
            joint_end.sum(),
            p_block.sum(),
            joint_block.sum(),
        ]
    names = (
        "old_endpoint_shape",
        "endpoint_peak",
        "endpoint_joint",
        "block_peak",
        "block_joint",
    )
    result = {}
    for name, total in zip(names, totals, strict=True):
        estimate = total / n
        result[name] = dict(
            count=int(total),
            fraction=float(estimate),
            mcse=round(math.sqrt(estimate * (1 - estimate) / n), 6),
        )
    return dict(scenario=kind, persistence=rho, outcomes=result)


def simulate(n=REPS):
    import numpy as np

    if type(n) is not int or n < 1:
        raise ValueError("positive replication count required")
    streams = np.random.SeedSequence(RNG_SEED).spawn(len(SCENARIOS))
    return dict(
        synthetic=True,
        official_observations=0,
        seed=RNG_SEED,
        trials_per_scenario=n,
        widths=WIDTHS,
        arms=ARMS,
        block=BLOCK,
        paired_seeds=SEEDS,
        design_screen=[
            dict(
                length=b,
                results=run_case("task_peaks", rho, np.random.default_rng(39011), n, b),
            )
            for b in (40, 60, 80, 100)
            for rho in (0.60, 0.95)
        ],
        probabilities={kind: rates(kind).tolist() for kind, _ in SCENARIOS},
        rows=[
            run_case(kind, rho, np.random.default_rng(seed), n)
            for (kind, rho), seed in zip(SCENARIOS, streams, strict=True)
        ],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reps", type=int, default=REPS)
    args = cli.parse_args()
    result = simulate(args.reps)
    with args.output.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    for scenario in result["rows"]:
        print(
            scenario["scenario"],
            scenario["persistence"],
            [r["fraction"] for r in scenario["outcomes"].values()],
        )
