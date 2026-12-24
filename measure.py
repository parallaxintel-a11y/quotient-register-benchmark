"""Optional sizing proxy on local synthetic strings. Supply cached o200k_base."""

import json
import os
from functools import lru_cache
from hashlib import sha256
from math import ceil
from pathlib import Path

from budget import CELLS, PERIODS, SEEDS, Usage
from ledger import (
    BASE,
    DEMO,
    POOLS,
    document,
    encode_state,
    system_text,
    update,
    user_text,
)
from runner import ATTEST, CAPS, CEILING, MEMORY, RETRY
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
):
    """Tokenize components once. Retain every visible message when counting replay."""
    if input_ratio < 1:
        raise ValueError("calibration must not shrink the input proxy")
    extra = extra_output or {}

    def outsize(phase, raw):
        return min(CAPS[phase], count(encode(raw)) + extra.get(phase, 0))

    def charge(u, n, out):
        u.add(ceil(n * input_ratio), out)

    count = lru_cache(maxsize=65536)(token_count)
    normal, stress = Usage(), Usage()
    by_track = {t: Usage() for t in "AB"}
    first = 0
    surfaces = {t: [] for t in "AB"}
    for track, memory, gate, k in cells:
        initial = count(system_text(track, k, gate)) + 12
        for seed in seeds:
            truth = (0,) * (POOLS[track] + 1)
            carry = (0,) * k
            history = longer = 0
            for step in range(periods):
                doc = document(seed, step, track)
                alpha = alphabet if step == periods - 1 else BASE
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
        initial_extractions=first,
        tokenizer="o200k_base proxy",
        mean_surface_tokens={
            t: round(sum(v) / len(v), 4) for t, v in surfaces.items() if v
        },
        no_retry=normal.summary(),
        tracks={t: v.summary() for t, v in by_track.items()},
        every_hard_period_retried=stress.summary(),
        indicative_within_ceiling={
            "no_retry": normal.cost <= CEILING,
            "all_retries": stress.cost <= CEILING,
        },
    )


if __name__ == "__main__":
    print(json.dumps(measure(load_counter()), indent=2))
