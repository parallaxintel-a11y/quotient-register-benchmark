"""Optional sizing proxy on local synthetic strings. Supply cached o200k_base."""

import json
import os
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from math import ceil
from pathlib import Path

from budget import CELLS, PERIODS, SEEDS, Usage, CACHE_MIN
from cache_sizing import Prefixes
from ledger import (
    DEMO,
    POOLS,
    document,
    encode_state,
    system_text,
    update,
    user_text,
)
from runner import ATTEST, CAPS, CEILING, MEMORY, RETRY
from transfer import schedule
from stages import SMOKE, WIPED, GROWING, PILOT_SEEDS
from wire import encode


def load_counter():
    p = Path(os.environ["TIKTOKEN_CACHE_DIR"])
    raw = p / "fb374d419588a4632f3f557e76b4b70aebbca790"
    # Never ask a provider for token counts and never fetch an encoding implicitly.
    if (
        sha256(raw.read_bytes()).hexdigest()
        != "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"
    ):
        raise ValueError("supply the verified o200k_base cache file")
    from unittest.mock import patch

    import tiktoken

    with patch("tiktoken.load.read_file", side_effect=RuntimeError("cache miss")):
        enc = tiktoken.get_encoding("o200k_base")
    return lambda t: len(enc.encode_ordinary(t))


def measure(
    token_count,
    cells=CELLS,
    periods=PERIODS,
    seeds=tuple(range(SEEDS)),
    *,
    input_ratio=1,
    extra_output=None,
    alphabet=DEMO,
    planning_share=None,
):
    """Tokenize components once. Retain every visible message when counting replay."""
    if input_ratio < 1:
        raise ValueError("calibration must not shrink the input proxy")
    extra = extra_output or {}

    def outsize(phase, raw):
        return min(CAPS[phase], count(encode(raw)) + extra.get(phase, 0))

    def charge(u, n, out):
        n = ceil(n * input_ratio)
        u.add(n, out)
        if u is not normal and u is not stress:
            return
        predictor = standard_cache if u is normal else stress_cache
        if planning_share is not None:
            assumed = planned[0 if u is normal else 1]
            reads = writes = 0
            if n >= CACHE_MIN:
                if memory == "grow" and predictor.previous >= CACHE_MIN:
                    reads = min(int(n * planning_share), predictor.previous)
                writes = n - reads
            assumed.add(n, out, cached_tokens=reads, cache_write_tokens=writes)
        predictor.observe(n)

    count = lru_cache(maxsize=65536)(token_count)
    if planning_share is not None and not 0 <= planning_share <= 1:
        raise ValueError("invalid read share")
    planned = (Usage(), Usage())
    normal, stress = Usage(), Usage()
    standard_cache, stress_cache = Prefixes(), Prefixes()
    by_track = {t: Usage() for t in "AB"}
    first = 0
    alphabets = schedule(periods, alphabet)
    surfaces = {t: [] for t in "AB"}
    for track, memory, gate, k in cells:
        initial = count(system_text(track, k, gate)) + 12
        for seed in seeds:
            truth = (0,) * (POOLS[track] + 1)
            carry = (0,) * k
            history = longer = 0
            standard_cache.reset()
            stress_cache.reset()
            for step in range(periods):
                if memory == "wipe":
                    standard_cache.reset()
                    stress_cache.reset()
                doc = document(seed, step, track)
                alpha = alphabets[step]
                query = user_text(carry, doc, alpha)
                truth = update(truth, doc, track)
                prediction = outsize(
                    "score", {"closes": truth[:-1], "regime": truth[-1]}
                )
                carry = encode_state(truth, k)
                extraction = outsize("memory", {"register": carry})
                start = count(query) + 4
                if k == 2 and memory == "wipe" and gate == "soft":
                    surfaces[track].append(count(doc.render(alpha)))
                # Add framing independently for each role.
                half = start + prediction + 8 + count(MEMORY)
                end = half + extraction + 4
                base = initial + history
                calls = [(start, prediction), (half, extraction)]
                if gate == "soft":
                    end += 4 + count(ATTEST)
                    seal = outsize("attest", {"attest": 1})
                    calls.append((end, seal))
                    end += seal + 4
                for offset, out in calls:
                    charge(normal, base + offset, out)
                    charge(by_track[track], base + offset, out)
                    charge(stress, base + longer + offset, out)
                if gate == "hard":
                    retry = end + count(RETRY) + 4
                    charge(stress, base + longer + retry, prediction)
                    more = retry + prediction + 8 + count(MEMORY)
                    charge(stress, base + longer + more, extraction)
                    if memory == "grow":
                        longer += more + extraction + 4 - end
                if memory == "grow":
                    history += end
                first += 1
    return dict(
        synthetic=True,
        pilot_based=None
        if planning_share is None
        else {name: x.summary() for name, x in zip(SCENARIOS, planned, strict=True)},
        initial_extractions=first,
        tokenizer="o200k_base proxy",
        mean_surface_tokens={
            t: round(sum(v) / len(v), 4) for t, v in surfaces.items() if v
        },
        no_retry=normal.summary(),
        cache_scenarios=dict(
            no_retry=standard_cache.scenarios(normal),
            every_hard_period_retried=stress_cache.scenarios(stress),
        ),
        tracks={t: v.summary() for t, v in by_track.items()},
        every_hard_period_retried=stress.summary(),
        indicative_within_ceiling={
            "no_retry": normal.cost <= CEILING,
            "all_retries": stress.cost <= CEILING,
        },
    )


SCENARIOS = ("no_retry", "every_hard_period_retried")


def together(parts):
    combined = {}
    for scenario in SCENARIOS:
        totals = Usage()
        for data in parts:
            line = data[scenario]
            for key in ("inputs", "outputs", "calls", "long_in", "long_out"):
                setattr(totals, key, getattr(totals, key) + line[key])
            totals.max_request = max(totals.max_request, line["max_request"])
        combined[scenario] = totals.summary()
    return combined


def practice_sizes(counter, **calibration):
    tiny = together(
        [
            measure(
                counter, cells=(spec[:4],), periods=5, seeds=(spec[-1],), **calibration
            )
            for spec in SMOKE
        ]
    )
    pilot_cells = tuple(dict.fromkeys(c[:4] for c in WIPED))
    wiped = measure(counter, cells=pilot_cells, seeds=PILOT_SEEDS, **calibration)
    growing = measure(
        counter, cells=tuple(c[:4] for c in GROWING), seeds=(201,), **calibration
    )
    parts = [wiped, growing]
    combined = together(parts)
    from cache_sizing import RATES

    cache = {}
    for arm in SCENARIOS:
        cache[arm] = {}
        for i in RATES:
            segment = [p["cache_scenarios"][arm][str(i)] for p in parts]
            stats = {
                k: sum(x[k] for x in segment)
                for k in ("read_tokens", "write_tokens", "ordinary_tokens")
            }
            stats["standard_usd"] = str(
                sum(Decimal(x["standard_usd"]) for x in segment)
            )
            stats["read_share"] = round(
                stats["read_tokens"] / combined[arm]["inputs"], 6
            )
            cache[arm][str(i)] = stats
    pilot = dict(
        combined,
        synthetic=True,
        initial_extractions=sum(p["initial_extractions"] for p in parts),
        cache_scenarios=cache,
    )
    return tiny, pilot


def campaign(counter):
    sweep = measure(counter)
    tiny, pilot = practice_sizes(counter)
    combined = together([tiny, pilot, sweep])
    return dict(
        sweep,
        smoke=tiny,
        pilot=pilot,
        combined=combined,
        combined_headroom_usd={
            k: str(CEILING - Decimal(v["standard_usd"])) for k, v in combined.items()
        },
    )


if __name__ == "__main__":
    print(json.dumps(campaign(load_counter()), indent=2))
