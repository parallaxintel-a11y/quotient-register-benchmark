"""Exactly three stages. A stage never launches its successor."""

from budget import CELLS, PERIODS, SEEDS

PROTOCOL = "parallax-2026-12-24-v3"
SMOKE = (("A", "wipe", "soft", 4, 101), ("B", "grow", "hard", 7, 102))
PILOT_SEEDS = (201, 202)
WIPED = tuple(
    (track, "wipe", "hard", k, seed)
    for track, k in (("A", 4), ("A", 24), ("B", 7), ("B", 24))
    for seed in PILOT_SEEDS
)


GROWING = (("A", "grow", "hard", 4, 201), ("B", "grow", "hard", 7, 201))
PILOT = WIPED + GROWING
CANDIDATES = (10, 20, 30)


def grid(seed_count=SEEDS):
    if type(seed_count) is not int or seed_count not in CANDIDATES:
        raise ValueError("reviewed sweep size must be 10, 20 or 30 paired seeds")
    return tuple((*c, s) for c in CELLS for s in range(seed_count))


def plan(stage, seed_count=SEEDS):
    if stage != "sweep" and seed_count != SEEDS:
        raise ValueError("practice design is fixed")
    if stage == "smoke":
        return SMOKE, 5
    if stage == "pilot":
        return PILOT, PERIODS
    if stage == "sweep":
        return grid(seed_count), PERIODS
    raise ValueError("expected smoke, pilot or sweep")


def identify(cells, periods):
    cells = tuple(map(tuple, cells))
    for stage in ("smoke", "pilot", "sweep"):
        for n in CANDIDATES if stage == "sweep" else (SEEDS,):
            if (cells, periods) == plan(stage, n):
                return stage
    raise ValueError("unrecognized stage, periods or seed order")
