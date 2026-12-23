"""Optional sizing proxy on local synthetic strings. Supply cached o200k_base."""

import json
import os
from hashlib import sha256
from pathlib import Path

from budget import CELLS, PERIODS, SEEDS, Usage
from ledger_mock import fixture, instruction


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


def measure(count, seeds=SEEDS, periods=PERIODS):
    all_runs = {}
    for retry in (False, True):
        usage = Usage()
        by_track = {t: Usage() for t in "AB"}
        sizes = []
        for cell in CELLS:
            track, memory, gate, k = cell
            prefix = count(instruction(track, k, gate)) + 12
            for seed in range(seeds):
                history = 0
                for rec in fixture(cell, seed, periods, retry):
                    q, a, confirm, b = map(count, rec)
                    before = prefix + history + q + 4
                    retained = q + a + 8
                    for acc in (usage, by_track[track]):
                        acc.add(before, a)
                        if confirm:
                            acc.add(before + a + confirm + 8, b)
                    if confirm:
                        retained += confirm + b + 8
                    if memory == "grow":
                        history += retained
                        sizes.append(retained)
        all_runs["all_hard_retry" if retry else "no_hard_retry"] = {
            "estimate": usage.summary(),
            "tracks": {k: v.summary() for k, v in by_track.items()},
            "mean_increment": round(sum(sizes) / len(sizes), 2),
            "max_increment": max(sizes),
        }
    return {
        "encoding": "o200k_base proxy, approximate framing",
        "synthetic": True,
        "cells": len(CELLS),
        "seeds_per_cell": seeds,
        "periods": periods,
        "scenarios": all_runs,
    }


if __name__ == "__main__":
    print(json.dumps(measure(load_counter()), indent=2))
