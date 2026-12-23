"""Local token and cost arithmetic. Never creates a billable request."""

import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from itertools import product

WIDTHS = (2, 4, 5, 6, 7, 9, 14, 24)
CELLS = tuple(product("AB", ("wipe", "grow"), ("soft", "hard"), WIDTHS))
PERIODS = 200
SEEDS = 10


@dataclass
class Usage:
    calls: int = 0
    inputs: int = 0
    outputs: int = 0
    max_request: int = 0
    long_in: int = 0
    long_out: int = 0

    def add(self, n_in, n_out, count=1):
        if any(type(n) is not int or n < 0 for n in (n_in, n_out, count)):
            raise ValueError("nonnegative integer counts required")
        if count == 0:
            return
        if n_in + n_out > 1_050_000 or n_out > 128_000:
            raise ValueError("outside proposed model window, do not truncate")
        self.calls += count
        self.inputs += count * n_in
        self.outputs += count * n_out
        self.max_request = max(self.max_request, n_in)
        if n_in > 272_000:
            self.long_in += count * n_in
            self.long_out += count * n_out

    @property
    def cost(self):
        # Hundredths of a US dollar per million tokens, standard untiered request.
        units = (
            10 * self.inputs
            + 50 * self.outputs
            + 10 * self.long_in
            + 25 * self.long_out
        )
        return Decimal(units) / 100_000_000

    def summary(self):
        return dict(**asdict(self), standard_usd=str(self.cost))


def envelope(
    fresh=900, keep=500, extract=120, extra=160, attest=8, retry=False, hard_keep=None
):
    if hard_keep is None:
        hard_keep = keep
    u = Usage()
    for _, memory, gate, _ in CELLS:
        growth = hard_keep if gate == "hard" else keep
        for i in range(PERIODS):
            n = fresh + (i * growth if memory == "grow" else 0)
            u.add(n, extract, SEEDS)
            if gate == "soft":
                u.add(n + extra, attest, SEEDS)
            elif retry:
                u.add(n + extra, extract, SEEDS)
    return u


def estimates():
    return {
        "baseline": envelope().summary(),
        "all_hard_retry_fixed_history": envelope(retry=True).summary(),
        "all_hard_retry_including_extra_history": envelope(
            retry=True, hard_keep=660
        ).summary(),
        "longer_trace_sensitivity": envelope(
            1100, 700, 180, 220, 12, True, 920
        ).summary(),
    }


if __name__ == "__main__":
    print(json.dumps(estimates(), indent=2))
