"""Exactly three stages. A stage never launches its successor."""

from budget import CELLS, PERIODS, SEEDS

PROTOCOL = "parallax-2026-12-24-v2"
SMOKE = (("A", "wipe", "soft", 4, 101), ("B", "grow", "hard", 7, 102))
PILOT_SEEDS = (201, 202)
PILOT = tuple(
    (track, "wipe", "hard", k, seed)
    for track, k in (("A", 4), ("A", 24), ("B", 7), ("B", 24))
    for seed in PILOT_SEEDS
)


def grid():
    return tuple((*c, s) for c in CELLS for s in range(SEEDS))


def plan(stage):
    if stage == "smoke":
        return SMOKE, 5
    if stage == "pilot":
        return PILOT, PERIODS
    if stage == "sweep":
        return grid(), PERIODS
    raise ValueError("expected smoke, pilot or sweep")


def identify(cells, periods):
    for stage in ("smoke", "pilot", "sweep"):
        if (tuple(map(tuple, cells)), periods) == plan(stage):
            return stage
    raise ValueError("unrecognized stage, periods or seed order")
