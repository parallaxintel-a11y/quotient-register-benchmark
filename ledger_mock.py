"""A local, synthetic plumbing check. Contains no network or provider client."""

import json
from dataclasses import dataclass
from hashlib import sha256
from random import Random

from budget import WIDTHS

LIM = 999999
MOD = 2 * LIM + 1
POOLS = {"A": 3, "B": 6}
SIGNS = ("P", "N")


def wrap(v):
    return (v + LIM) % MOD - LIM


def check(values, k):
    if type(values) is not list or len(values) != k or k not in WIDTHS:
        raise ValueError("positional width")
    for v in values:
        if not (type(v) is int and -LIM <= v <= LIM or type(v) is str and v in SIGNS):
            raise ValueError("slot type or range")
    return values


def parse_wire(s, k):
    v = check(json.loads(s), k)
    if dump(v) != s:
        raise ValueError("noncanonical wire")
    return v


def dump(x):
    return json.dumps(x, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class Document:
    flip: bool
    # Each line contains one or two postings. No hidden answers in a document.
    lines: tuple
    swaps: tuple

    @property
    def face(self):
        rows = ["F" if self.flip else "K"]
        rows += [" ".join(f"{i:02d}={v:+07d}" for i, v in row) for row in self.lines]
        rows[5:5] = [f"X {i:02d} {j:02d}" for i, j in self.swaps]
        return "\n".join(rows)


def document(seed, step, track, *, permute=True):
    q = POOLS[track]
    rng = Random(f"mock:post:{seed}:{step}")
    amounts = [rng.randint(-LIM, LIM) for _ in range(24)]
    flip = bool(rng.randrange(2))
    names = list(range(24))
    n = 24 // q
    if permute:
        perm = Random(f"mock:entity:{seed}:{step}")
        for start in range(0, 24, n):
            names[start : start + n] = perm.sample(range(start, start + n), n)
    posts = list(zip(names, amounts))
    rng.shuffle(posts)
    lines = [(z,) for z in posts[:8]] + [
        tuple(posts[i : i + 2]) for i in range(8, 24, 2)
    ]
    rng.shuffle(lines)
    i = rng.randrange(6) * 4
    g, h = (i, i + 1), (i + 1, i + 2)
    return Document(flip, tuple(lines), (g, h, h, g))


def aggregate(doc, track):
    q = POOLS[track]
    ids = list(range(24))
    for i, j in doc.swaps:
        ids[i], ids[j] = ids[j], ids[i]
    if ids != list(range(24)):
        raise ValueError("unclosed swaps")
    raw = [p for row in doc.lines for p in row]
    if sorted(i for i, _ in raw) != ids:
        raise ValueError("observable shape")
    d = [0] * q
    for i, amount in raw:
        d[i // (24 // q)] += amount
    return d


def advance(old, doc, track):
    x, b = old[:-1], old[-1]
    sign = 1 if b == "P" else -1
    ds = aggregate(doc, track)
    assert len(x) == len(ds)
    return [wrap(v + sign * d) for v, d in zip(x, ds)] + [SIGNS[(b == "N") ^ doc.flip]]


def project(state):
    repeats = 6 // (len(state) - 1)
    return [x for x in state[:-1] for _ in range(repeats)] + [state[-1]]


def gate_ok(old, doc, track, target):
    """Independent roll-forward check from desk totals and regime parity."""
    if type(target) is not list or len(target) != 7:
        return False
    if any(type(n) is not int or abs(n) > LIM for n in target[:6]):
        return False
    if target[-1] not in SIGNS or (target[-1] != old[-1]) != doc.flip:
        return False
    desk = [0] * 6
    for row in doc.lines:
        for i, amount in row:
            desk[i // 4] += amount
    stride = 6 // POOLS[track]
    for i in range(6):
        start = i // stride * stride
        change = sum(desk[start : start + stride]) * (1 if old[-1] == "P" else -1)
        if (target[i] - old[i // stride] - change) % MOD:
            return False
    return True


def instruction(track, k, gate):
    size = 24 // POOLS[track]
    return (
        f"Entities 00-23. Four per desk, consecutive. Each block of {size} consecutive entities "
        "shares a closing balance. All balances start at 0 in regime P. "
        "Apply signed postings in P, reverse their sign in N. Wrap sums modulo 1999999 into "
        "[-999999,999999]. X swaps two IDs. After posting, F flips P/N, K preserves it. "
        "Return two lines. First a compact JSON list of six desk closes in order followed "
        f"by the new regime. Then a compact JSON list of {k} memory slots. Each holds "
        "one signed integer in range or P/N as a string. No packing or extra text. "
        + (
            "You will re-read and attest."
            if gate == "soft"
            else "A failed check allows one retry."
        )
    )


def fixture(cell, seed, steps, retry=False):
    """Only for shape and sizing. Synthetic outputs intentionally use privileged state."""
    track, _memory, gate, k = cell
    state = [0] * POOLS[track] + ["P"]
    prev = [0] * k
    for step in range(steps):
        doc = document(seed, step, track)
        new = advance(state, doc, track)
        target = project(new)
        if not gate_ok(state, doc, track, target):
            raise RuntimeError("oracle disagreement")
        # Fill spare slots with realistic size values for estimating token usage.
        fillers = [v for row in doc.lines for _, v in row]
        register = (new + fillers)[:k]
        wire = dump(register)
        parse_wire(wire, k)
        user = "Memory " + dump(prev) + "\n" + doc.face
        answer = dump(target) + "\n" + wire
        if gate == "soft":
            yield user, answer, "Re-read your work. Attest with OK or NO.", "OK"
        elif retry:
            bad = target.copy()
            bad[0] = wrap(bad[0] + 1)
            if gate_ok(state, doc, track, bad):
                raise RuntimeError("bad closure admitted")
            yield (
                user,
                dump(bad) + "\n" + wire,
                "Failed. Re-extract this period once.",
                answer,
            )
        else:
            yield user, answer, "", ""
        prev, state = register, new


def smoke():
    # Exactly two synthetic trajectories, five periods each. No live smoke call.
    for seed, cell in enumerate([("A", "wipe", "soft", 4), ("B", "grow", "hard", 7)]):
        digest = sha256()
        for n, parts in enumerate(fixture(cell, seed, 5, True), 1):
            digest.update((dump(parts) + "\n").encode())
        print(
            dump(
                {
                    "mock": True,
                    "seed": seed,
                    "cell": cell,
                    "periods": n,
                    "sha256": digest.hexdigest(),
                }
            )
        )


if __name__ == "__main__":
    smoke()
