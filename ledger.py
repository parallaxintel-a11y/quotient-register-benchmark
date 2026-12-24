"""Seeded byte ledger. The scoring oracle never enters a model request."""

import re
from dataclasses import dataclass
from functools import lru_cache
from random import Random

from wire import carry_forward, parse_register

POOLS = {"A": 3, "B": 6}


@dataclass(frozen=True)
class Alphabet:
    names: tuple
    keep: str
    flip: str
    swap: str

    def __post_init__(self):
        symbols = self.names + (self.keep, self.flip, self.swap)
        if len(self.names) != 24 or len(set(symbols)) != 27:
            raise ValueError("need 24 unique entity names and three operation labels")
        if any(
            type(s) is not str or not re.fullmatch(r"[A-Za-z0-9_]{1,12}", s)
            for s in symbols
        ):
            raise ValueError("invalid surface token")

    def legend(self):
        label = "00..23" if self.names == BASE.names else " ".join(self.names)
        return "IDs " + label + "\nOps " + self.keep + " " + self.flip + " " + self.swap

    @property
    def tokens(self):
        return set(self.names + (self.keep, self.flip, self.swap))


BASE = Alphabet(tuple(f"{i:02d}" for i in range(24)), "K", "F", "X")
DEMO = Alphabet(
    tuple(f"{chr(65 + (7 * i + 3) % 24)}z" for i in range(24)), "ka", "te", "mi"
)


@dataclass(frozen=True)
class Document:
    flip: int
    lines: tuple
    swaps: tuple
    label: str

    def render(self, alphabet):
        names = alphabet.names
        head = (alphabet.keep, alphabet.flip)[self.flip] + " " + self.label
        rows = [" ".join(f"{names[i]}={v:d}" for i, v in row) for row in self.lines]
        rows[4:4] = [f"{alphabet.swap} {names[i]} {names[j]}" for i, j in self.swaps]
        return "\n".join((alphabet.legend(), head, *rows))


@lru_cache(maxsize=5000)
def document(seed, step, track, permuted=True):
    q = POOLS[track]
    rng = Random(f"post-v2/{seed}/{step}")
    # Full byte magnitudes are legal. Small signed postings make the smoke task tractable.
    values = [
        rng.randrange(-128, 128) if rng.randrange(256) == 0 else rng.randint(-5, 5)
        for _ in range(24)
    ]
    flip = rng.randrange(2)
    names = list(range(24))
    if permuted:
        perm = Random(f"names-v2/{seed}/{step}")
        size = 24 // q
        for i in range(0, 24, size):
            names[i : i + size] = perm.sample(range(i, i + size), size)
    postings = list(zip(names, values))
    rng.shuffle(postings)
    lines = [(p,) for p in postings[:8]] + [
        tuple(postings[i : i + 2]) for i in range(8, 24, 2)
    ]
    rng.shuffle(lines)
    i = 4 * rng.randrange(6)
    g, h = (i, i + 1), (i + 1, i + 2)
    return Document(flip, tuple(lines), (g, h, h, g), f"ref{rng.randrange(1000):03d}")


def aggregate(doc, track):
    ids = list(range(24))
    for i, j in doc.swaps:
        ids[i], ids[j] = ids[j], ids[i]
    if ids != list(range(24)):
        raise ValueError("unclosed exchange block")
    items = [p for row in doc.lines for p in row]
    if sorted(i for i, v in items) != ids or doc.flip not in (0, 1):
        raise ValueError("invalid posting coverage or opcode")
    q = POOLS[track]
    sums = [0] * q
    for i, v in items:
        sums[i * q // 24] += v
    return tuple(sums)


def update(old, doc, track):
    if len(old) != POOLS[track] + 1 or old[-1] not in (0, 1):
        raise ValueError("bad oracle state")
    sign = 1 - 2 * old[-1]
    return tuple(
        (c + sign * v) % 256
        for c, v in zip(old[:-1], aggregate(doc, track), strict=True)
    ) + (old[-1] ^ doc.flip,)


def system_text(track, k, gate):
    q = POOLS[track]
    if k < q + 1:
        storage = "Use all remaining bytes for quantities summing to the balance total mod 256. "
    else:
        storage = f"Bytes 2 to {q + 1} hold the pool balances in order. "
        if k > q + 1:
            storage += f"Bytes {q + 2} to {k} are free to use and excluded from checks of totals. "
    return (
        f"Ledger. IDs in order form {q} pools of {24 // q}. Start at zero. Each document lists "
        "ID aliases in order, then opcodes for keep, flip, swap. Ignore ref. "
        "Swap exchanges aliases. Regime 0 adds postings, 1 subtracts. "
        "Wrap each balance modulo 256, then apply the header to the regime. "
        f'Report {q} pool balances in order and the new bit as {{"closes":[...],"regime":0}}. '
        f'On request give {{"register":[...]}} of {k} integer bytes 0..255. '
        "Byte 1 is regime (read its parity). "
        + storage
        + "No packing. "
        + (
            'Self-check with {"attest":1} or {"attest":0}.'
            if gate == "soft"
            else "One fresh attempt on rejection."
        )
        + " Only the requested JSON."
    )


def user_text(carry, doc, alphabet):
    return carry_forward(carry) + "\n" + doc.render(alphabet) + "\nReport closes."


def encode_state(state, k):
    """Practice strategy. Merge the omitted pools into the last available slot."""
    balances, regime = state[:-1], state[-1]
    if k - 1 >= len(balances):
        return (regime, *balances, *([0] * (k - 1 - len(balances))))
    return (regime, *balances[: k - 2], sum(balances[k - 2 :]) % 256)


def mock_answer(text, track, k):
    """A second implementation that sees just a public input string."""
    rows = text.splitlines()
    memory = parse_register(rows[0], k)
    ids = rows[1].split()[1:]
    if ids == ["00..23"]:
        ids = list(BASE.names)
    _, keep, flip, swap = rows[2].split()
    header = rows[3].split()[0]
    q = POOLS[track]
    totals = (memory[1:] + [0] * q)[:q]
    parity = memory[0] % 2
    for line in rows[4:-1]:
        if line.split()[0] == swap:
            _, a, b = line.split()
            i, j = ids.index(a), ids.index(b)
            ids[i], ids[j] = ids[j], ids[i]
        else:
            for pair in line.split():
                name, amount = pair.split("=")
                group = ids.index(name) // (24 // q)
                totals[group] = (
                    totals[group] + (-1 if parity else 1) * int(amount)
                ) % 256
    if header not in (keep, flip):
        raise ValueError("bad header")
    return {"closes": totals, "regime": parity ^ int(header == flip)}
