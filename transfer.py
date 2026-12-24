"""One held-out alphabet per late decision, paired across all 640 trajectories."""

from dataclasses import dataclass
from itertools import product
from random import Random
from string import ascii_letters

from budget import PERIODS
from ledger import Alphabet, BASE, DEMO

BLOCK = 80
FIRST = PERIODS - BLOCK + 1


@dataclass(frozen=True)
class Bank:
    maps: tuple

    def __post_init__(self):
        if type(self.maps) is not tuple or len(self.maps) != BLOCK:
            raise ValueError("need 80 fixed terminal alphabets")
        seen = BASE.tokens | DEMO.tokens
        for alpha in self.maps:
            if not isinstance(alpha, Alphabet) or seen & alpha.tokens:
                raise ValueError("overlap between practice or terminal symbols")
            seen.update(alpha.tokens)

    @property
    def tokens(self):
        return set().union(*(a.tokens for a in self.maps))


def _bank(label, excluded):
    """Reproduce a bank locally. Only the sponsor chooses the sealed sweep maps."""
    names = ["".join(key) for key in product(ascii_letters, repeat=3)]
    pool = [x for x in names if x not in excluded and x not in ("Ops", "IDs", "ref")]
    draw = Random(label).sample(pool, BLOCK * 27)
    return Bank(
        tuple(
            Alphabet(tuple(draw[i : i + 24]), *draw[i + 24 : i + 27])
            for i in range(0, len(draw), 27)
        )
    )


PRACTICE = _bank("practice-only-transfer-20261224", frozenset())


def make_bank(label):
    """Optional local constructor. The sponsor retains its private seed and maps."""
    return _bank(label, PRACTICE.tokens)


def check_stage_maps(stage, alphabet):
    if stage == "smoke" and alphabet == DEMO:
        return
    if stage == "pilot" and alphabet == PRACTICE:
        return
    if (
        stage == "sweep"
        and isinstance(alphabet, Bank)
        and not (alphabet.tokens & PRACTICE.tokens)
    ):
        return
    raise ValueError("stage needs its own vocabulary, disjoint from the other stages")


def schedule(periods, alphabet):
    """DEMO selects the public surrogate in offline 200-period trajectories."""
    if periods == PERIODS:
        bank = PRACTICE if alphabet == DEMO else alphabet
        if not isinstance(bank, Bank):
            raise ValueError("a 200-period run requires a bank of disjoint maps")
        return (BASE,) * (FIRST - 1) + bank.maps
    if not isinstance(alphabet, Alphabet) or BASE.tokens & alphabet.tokens:
        raise ValueError("practice symbols must be unseen")
    return (BASE,) * (periods - 1) + (alphabet,)
