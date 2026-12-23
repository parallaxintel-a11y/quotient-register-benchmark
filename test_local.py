import unittest
from dataclasses import replace
from decimal import Decimal

from budget import CELLS, Usage, envelope
from ledger_mock import (
    LIM,
    MOD,
    POOLS,
    WIDTHS,
    Document,
    advance,
    aggregate,
    check,
    document,
    dump,
    fixture,
    gate_ok,
    parse_wire,
    project,
    wrap,
)
from measure import measure


class RegisterTests(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(len(set(CELLS)), 64)
        self.assertEqual(WIDTHS, (2, 4, 5, 6, 7, 9, 14, 24))
        self.assertEqual(len(CELLS) * 10 * 200, 128000)

    def test_finite_alphabet_bound(self):
        for q in POOLS.values():
            self.assertLess((MOD + 2) ** q, 2 * MOD**q)
            self.assertGreaterEqual((MOD + 2) ** (q + 1), 2 * MOD**q)

    def test_signed_ring(self):
        self.assertEqual(wrap(LIM + 1), -LIM)
        self.assertEqual(wrap(-LIM - 1), LIM)
        for x in (0, 1, LIM, -LIM, -50):
            for k in (-6, -1, 0, 1, 6):
                self.assertEqual(wrap(x + MOD * k), x)

    def test_regime_both_directions(self):
        for t, q in POOLS.items():
            lines = tuple(((i, 1 if i % 4 == 0 else 0),) for i in range(24))
            doc = Document(True, lines, ())
            state = [0] * q + ["P"]
            new = advance(state, doc, t)
            self.assertEqual(new, [6 // q] * q + ["N"])
            self.assertEqual(advance(new, doc, t), state)

    def test_canonical_fixed_slots(self):
        for k in WIDTHS:
            slots = [LIM, "P"] + [-LIM] * (k - 2)
            self.assertEqual(parse_wire(dump(slots), k), slots)
        for s in (
            "[0]",
            "[0,0,0]",
            '{"s0":1,"s1":2}',
            "[true,0]",
            "[1.0,0]",
            "[1e3,0]",
            "[1000000,0]",
            "[-1000000,0]",
            "[[],1]",
            "[null,0]",
            '[1,"P|N"]',
            '[1,"2"]',
            "[-0,0]",
            "[0, 0]",
            '[0,"Q"]',
            "[0,0]{}",
        ):
            with self.subTest(s=s), self.assertRaises(ValueError):
                parse_wire(s, 2)
        with self.assertRaises(ValueError):
            check([1, 2, 3], 3)

    def test_matching_and_permutation(self):
        for seed in range(10):
            for step in (0, 1, 4, 99, 199):
                pair = []
                for t in POOLS:
                    d = document(seed, step, t)
                    baseline = document(seed, step, t, permute=False)
                    self.assertEqual(aggregate(d, t), aggregate(baseline, t))
                    self.assertEqual(
                        aggregate(d, t),
                        aggregate(replace(d, lines=d.lines[::-1], swaps=()), t),
                    )
                    self.assertEqual(len(d.face.splitlines()) - 1, 20)
                    self.assertEqual(sum(map(len, d.lines)), 24)
                    self.assertEqual(d, document(seed, step, t))
                    with self.assertRaises(ValueError):
                        aggregate(replace(d, swaps=d.swaps[:-1]), t)
                    pair.append(
                        (d.flip, len(d.face), [v for row in d.lines for _, v in row])
                    )
                self.assertEqual(*pair)

    def test_gate_catches_a_single_error(self):
        for t, q in POOLS.items():
            s = [0] * q + ["P"]
            for step in range(200):
                d = document(71, step, t)
                new = advance(s, d, t)
                y = project(new)
                self.assertTrue(gate_ok(s, d, t, y))
                for j in range(7):
                    bad = list(y)
                    bad[j] = wrap(y[j] + 1) if j < 6 else ("P" if y[j] == "N" else "N")
                    self.assertFalse(gate_ok(s, d, t, bad))
                s = new

    def test_pairing_and_shape(self):
        for c in CELLS:
            a = list(fixture(c, 9, 5, True))
            self.assertEqual(a, list(fixture(c, 9, 5, True)))
            for prompt, answer, next_prompt, final in a:
                parse_wire(prompt.splitlines()[0].split(" ", 1)[1], c[3])
                parse_wire(answer.splitlines()[1], c[3])
                self.assertNotIn("seed", prompt)
                self.assertNotIn("history", prompt)
                if c[2] == "hard":
                    self.assertNotEqual(answer, final)
                    parse_wire(final.splitlines()[1], c[3])
                else:
                    self.assertEqual(final, "OK")

    def test_estimates(self):
        a, b = envelope(), envelope(retry=True)
        self.assertEqual(a.calls, 192000)
        self.assertEqual(b.calls, 256000)
        self.assertEqual(
            a.inputs, 192000 * 900 + 480 * sum(range(200)) * 500 + 64000 * 160
        )
        self.assertEqual(a.cost, Decimal("503.84"))
        self.assertEqual(b.cost, Decimal("673.664"))
        self.assertEqual(envelope(retry=True, hard_keep=660).cost, Decimal("775.552"))

    def test_meter_boundary(self):
        u = Usage()
        u.add(272000, 10)
        u.add(272001, 10)
        self.assertEqual(u.long_in, 272001)
        self.assertEqual(u.long_out, 10)
        self.assertEqual(u.cost, Decimal("0.0816127"))
        for args in ((-1, 0), (10, True), (10, 200000), (1040000, 10001)):
            with self.assertRaises(ValueError):
                u.add(*args)

    def test_transcript_accounting(self):
        x = measure(lambda s: 1 if s else 0, seeds=1, periods=2)
        a, b = [v["estimate"] for v in x["scenarios"].values()]
        self.assertEqual((a["calls"], b["calls"]), (192, 256))
        # 18 per first call, 28 per second. Add the full prior messages on the growing arm.
        self.assertEqual(a["inputs"], 128 * 18 + 64 * 28 + 16 * (20 * 2 + 10))
        self.assertEqual(b["inputs"], 128 * 18 + 128 * 28 + 32 * 20 * 2)
        self.assertEqual((a["outputs"], b["outputs"]), (192, 256))


if __name__ == "__main__":
    unittest.main()
