"""Local token and cost arithmetic. Never creates a billable request."""

from dataclasses import asdict, dataclass
from decimal import Decimal
from itertools import product

WIDTHS = (2, 3, 4, 6, 7, 9, 14, 24)
CELLS = tuple(product("AB", ("wipe", "grow"), ("soft", "hard"), WIDTHS))
PERIODS = 200
SEEDS = 10  # reference grid size, not an authorization
CACHE_MIN = 1024
LONG = 272_000


@dataclass
class Usage:
    calls: int = 0
    inputs: int = 0
    outputs: int = 0
    max_request: int = 0
    long_in: int = 0
    long_out: int = 0
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    long_reads: int = 0
    long_writes: int = 0

    def add(self, n_in, n_out, count=1, *, cached_tokens=0, cache_write_tokens=0):
        if any(
            type(n) is not int or n < 0
            for n in (n_in, n_out, count, cached_tokens, cache_write_tokens)
        ):
            raise ValueError("nonnegative integer counts required")
        if cached_tokens + cache_write_tokens > n_in:
            raise ValueError("cached reads and writes must partition input")
        if count == 0:
            return
        if n_in > 922_000 or n_out > 128_000 or n_in + n_out > 1_050_000:
            raise ValueError("outside proposed model window, do not truncate")
        self.calls += count
        self.inputs += count * n_in
        self.outputs += count * n_out
        self.max_request = max(self.max_request, n_in)
        self.cached_tokens += count * cached_tokens
        self.cache_write_tokens += count * cache_write_tokens
        if n_in > LONG:
            self.long_in += count * n_in
            self.long_out += count * n_out
            self.long_reads += count * cached_tokens
            self.long_writes += count * cache_write_tokens

    def record(self, entry):
        self.add(
            entry["input_tokens"],
            entry["output_tokens"],
            cached_tokens=entry["cached_tokens"],
            cache_write_tokens=entry["cache_write_tokens"],
        )

    @property
    def cost(self):
        # Integer billionths of a US dollar. A token belongs to exactly one
        # input bucket. Double all input rates above the full-prompt threshold.
        reads = self.cached_tokens + self.long_reads
        writes = self.cache_write_tokens + self.long_writes
        ordinary = self.inputs + self.long_in - reads - writes
        units = (
            100 * ordinary
            + 10 * reads
            + 125 * writes
            + 500 * self.outputs
            + 250 * self.long_out
        )
        return Decimal(units) / 1_000_000_000

    def summary(self):
        return dict(
            **asdict(self),
            uncached_tokens=self.inputs - self.cached_tokens - self.cache_write_tokens,
            standard_usd=str(self.cost),
        )


def reserve_price(bound, cap):
    """No hit credit. Cover the full input, plus any possible 30-minute writes."""
    u = Usage()
    u.add(bound, cap, cache_write_tokens=bound if bound >= CACHE_MIN else 0)
    return u.cost
