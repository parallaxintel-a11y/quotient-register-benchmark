"""Input-cost sensitivity for the actual sequence of compact proxy prompts."""

from dataclasses import dataclass, asdict
from decimal import Decimal
from budget import CACHE_MIN, LONG, Usage

RATES = (0, 80, 90, 95, 99, 100)


@dataclass
class Prefixes:
    eligible: int = 0
    reusable: int = 0
    long_eligible: int = 0
    long_reusable: int = 0
    previous: int = 0

    def reset(self):
        self.previous = 0

    def observe(self, n):
        # No reuse across distinct trajectories or wipes. Approximate eligible
        # common prefix by the previous prompt within the visible dialogue.
        read = (
            min(n, self.previous)
            if self.previous >= CACHE_MIN and n >= CACHE_MIN
            else 0
        )
        self.previous = n
        if n < CACHE_MIN:
            return
        self.eligible += n
        self.reusable += read
        if n > LONG:
            self.long_eligible += n
            self.long_reusable += read

    def scenarios(self, base):
        # Stress the price of every eligible token not reused at the write rate.
        series = {}
        for percentage in RATES:
            u = Usage(**asdict(base))
            short = (self.reusable - self.long_reusable) * percentage // 100
            u.long_reads = self.long_reusable * percentage // 100
            u.cached_tokens = short + u.long_reads
            u.cache_write_tokens = self.eligible - u.cached_tokens
            u.long_writes = self.long_eligible - u.long_reads
            series[str(percentage)] = dict(
                read_tokens=u.cached_tokens,
                write_tokens=u.cache_write_tokens,
                ordinary_tokens=u.inputs - self.eligible,
                read_share=round(u.cached_tokens / u.inputs, 6) if u.inputs else None,
                standard_usd=str(u.cost),
            )
        return series


def combined_scenarios(parts, prior=Decimal(0)):
    """Each part is one stage's prefix sensitivity table. Prior is settled spend."""
    return {
        retry: {
            str(pct): str(
                prior
                + sum(Decimal(part[retry][str(pct)]["standard_usd"]) for part in parts)
            )
            for pct in RATES
        }
        for retry in parts[0]
    }


def sweep_sizes(count, *, alphabet=None):
    from measure import measure, practice_sizes, SCENARIOS
    from ledger import DEMO
    from stages import SMOKE, CANDIDATES

    data = {}
    smoke = [
        measure(count, cells=(cell[:4],), periods=5, seeds=(cell[-1],))[
            "cache_scenarios"
        ]
        for cell in SMOKE
    ]
    _, pilot = practice_sizes(count)
    for n in CANDIDATES:
        s = measure(
            count,
            seeds=tuple(range(n)),
            alphabet=DEMO if alphabet is None else alphabet,
        )
        cases = s["cache_scenarios"]
        full = combined_scenarios([*smoke, pilot["cache_scenarios"], cases])
        data[str(n)] = dict(
            trajectories=n * 64,
            sweep_baseline={name: s[name] for name in SCENARIOS},
            sweep_sensitivity=cases,
            combined_usd=full,
        )
    return dict(
        assumptions="Synthetic compact responses. Percent of estimated reusable prefix read. All other eligible tokens charged as writes. No hidden cache benefit or authorization.",
        synthetic=True,
        model_calls=0,
        reference_and_alternative=data,
    )


if __name__ == "__main__":
    import json
    from measure import load_counter

    print(json.dumps(sweep_sizes(load_counter()), indent=2))
