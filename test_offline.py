import json
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock

import wire
from analyze import paired, probe, profile, summarize
from budget import CELLS, WIDTHS, Usage
from conformance import verify as check_wire
from gate import passes
from ledger import BASE, DEMO, POOLS, aggregate, document, encode_state, update
from measure import measure
from replay import audit
from runner import (
    SMOKE,
    Guard,
    LimitError,
    Local,
    Reply,
    Request,
    grade,
    grid,
    play,
    write_run,
)
from verify import SMOKE_HASH
from wire import WireError, attest, encode, readout, register


class WireTests(unittest.TestCase):
    def test_registered_widths(self):
        for k in WIDTHS:
            values = [0, 255] + list(range(k - 2))
            self.assertEqual(register(encode({"register": values}), k), tuple(values))
        with self.assertRaises(WireError):
            register('{"register":[0]}', 1)

    def test_reject_types_keys_and_invalid_values(self):
        values = (
            "null",
            "1.0",
            "true",
            "false",
            "-1",
            "256",
            "1e0",
            '""',
            '"4"',
            "[1]",
            "{}",
            "NaN",
            "Infinity",
        )
        examples = ['{"register":[' + v + ",0]}" for v in values] + [
            "[]",
            '{"register":[1]}',
            '{"register":[1,2,3]}',
            '{"register":[0,0],"hidden":1}',
            '{"register":[1,2],"register":[3,4]}',
            'answer {"register":[1,2]}',
            '{"register":[1,2]}\n{}',
            '{"register":[0,1,]}',
            '{"register":[0,1]} // ok',
            b'{"register":[0,1]}',
        ]
        for raw in examples:
            with self.subTest(raw=raw), self.assertRaises(WireError):
                register(raw, 2)

    def test_attestation(self):
        self.assertEqual(attest('{"attest":1}', 8), 1)
        self.assertEqual(attest('{"attest":0}', 3), 0)
        for raw, n in [
            ('{"attest":2}', 3),
            ('{"attest":true}', 3),
            ('{"attest":0}', 9),
            ('{"attest":0}', 0),
        ]:
            with self.assertRaises(WireError):
                attest(raw, n)

    def test_readout(self):
        self.assertEqual(
            readout('{"regime":1,"closes":[1,2,3,4,5,6]}', 6), (1, 2, 3, 4, 5, 6, 1)
        )
        for s in (
            '{"regime":0,"closes":[1]}',
            '{"regime":2,"closes":[1,2,3,4,5,6]}',
            '{"register":[1,2]}',
        ):
            with self.assertRaises(WireError):
                readout(s, 6)


class GeneratorTests(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(len(set(CELLS)), 64)
        self.assertEqual(len(set(grid())), 640)
        self.assertEqual(WIDTHS, (2, 3, 4, 6, 7, 9, 14, 24))

    def test_byte_witnesses_and_parity(self):
        for t, q in POOLS.items():
            doc = document(1, 2, t)
            for value in range(256):
                signed = value if value < 128 else value - 256
                rows = tuple(
                    tuple((i, signed if i % (24 // q) == 0 else 0) for i, v in row)
                    for row in doc.lines
                )
                d = replace(doc, flip=1, lines=rows)
                zero = (0,) * (q + 1)
                state = update(zero, d, t)
                self.assertEqual(state, (value,) * q + (1,))
                self.assertEqual(update(state, d, t), zero)
                reg = encode_state(state, q + 1)
                self.assertTrue(passes(zero, d.render(BASE), state, reg))
                for j in range(q + 1):
                    y = list(state)
                    y[j] ^= 1
                    self.assertFalse(passes(zero, d.render(BASE), y, reg))

    def test_noise_and_matched_observations(self):
        for seed in range(10):
            for step in range(200):
                a, b = (document(seed, step, t) for t in "AB")
                self.assertEqual(
                    [v for r in a.lines for i, v in r],
                    [v for r in b.lines for i, v in r],
                )
                self.assertEqual((a.label, a.flip, a.swaps), (b.label, b.flip, b.swaps))
                alpha = DEMO if step == 199 else BASE
                self.assertEqual(len(a.render(alpha)), len(b.render(alpha)))
                for t, d in zip("AB", (a, b), strict=True):
                    self.assertEqual(len(d.lines) + len(d.swaps), 20)
                    raw = aggregate(document(seed, step, t, False), t)
                    self.assertEqual(aggregate(d, t), raw)
                    clean = replace(d, label="noise", lines=d.lines[::-1], swaps=())
                    self.assertEqual(aggregate(clean, t), raw)

    def test_illegal_mutations_fail_closed(self):
        d = document(1, 3, "B")
        for bad in (replace(d, lines=d.lines[:-1]), replace(d, swaps=d.swaps[:-1])):
            with self.assertRaises(ValueError):
                aggregate(bad, "B")
        with self.assertRaises(ValueError):
            replace(DEMO, flip=DEMO.keep)


class Instrument(Local):
    def __init__(self, cell, *, bad_memory=0, bad_attestation=None, inject=False):
        super().__init__(cell, inject=inject)
        self.requests = []
        self.bad_memory = bad_memory
        self.bad_attestation = bad_attestation

    def answer(self, req):
        self.requests.append(req)
        response = super().answer(req)
        if req.phase == "memory" and self.bad_memory:
            self.bad_memory -= 1
            return replace(response, raw='{"register":[false]}')
        if req.phase == "attest" and self.bad_attestation is not None:
            return replace(response, raw=self.bad_attestation)
        return response


class ProtocolTests(unittest.TestCase):
    def test_wipe_and_history(self):
        for memory in ("wipe", "grow"):
            cell = ("B", memory, "soft", 7, 1)
            backend = Instrument(cell)
            rows = list(play(cell, 4, backend, Guard()))
            self.assertTrue(all(r["alive"] for r in rows))
            scores = [r for r in backend.requests if r.phase == "score"]
            self.assertEqual(
                [len(r.messages) for r in scores],
                [2] * 4 if memory == "wipe" else [2, 8, 14, 20],
            )
            for i, req in enumerate(scores):
                self.assertEqual(DEMO.legend() in req.messages[-1][1], i == 3)
                self.assertTrue(
                    req.messages[-1][1].startswith(
                        wire.carry_forward(rows[i]["start"]) + "\n"
                    )
                )
                if i:
                    self.assertEqual(rows[i]["start"], rows[i - 1]["register"])
            with self.assertRaises(ValueError):
                list(play(cell, 1, backend, Guard(), alphabet=BASE))

    def test_retry_and_wrong_gate(self):
        cell = SMOKE[1]
        for backend in (Instrument(cell, bad_memory=1), Instrument(cell, inject=True)):
            rows = list(play(cell, 3, backend, Guard()))
            self.assertEqual([len(r["attempts"]) for r in rows], [2, 1, 1])
            self.assertTrue(rows[-1]["alive"])
            self.assertFalse(any(r.phase == "attest" for r in backend.requests))

    def test_terminal_no_register(self):
        for cell in SMOKE:
            rows = list(play(cell, 5, Instrument(cell, bad_memory=3), Guard()))
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(rows[0]["attempts"]), 1 if cell[2] == "soft" else 2)
            self.assertTrue(rows[0]["terminal"])
            counts, curves, pairs = summarize(rows, cell[0], 5)
            self.assertEqual(curves["survival"], [0] * 5)
            self.assertEqual(pairs, [])

    def test_signed_self_assessment_does_not_override_score(self):
        for raw, ok in (('{"attest":0}', True), ('{"attest":null}', False)):
            cell = SMOKE[0]
            rows = list(play(cell, 1, Instrument(cell, bad_attestation=raw), Guard()))
            self.assertEqual(rows[0]["alive"], ok)
            self.assertTrue(rows[0]["exact"])
            self.assertEqual(len(rows[0]["attempts"]), 1)
        rows = list(play(cell, 2, Instrument(cell, inject=True), Guard()))
        self.assertTrue(rows[1]["exact"])
        self.assertFalse(rows[1]["alive"])

    def test_parser_disagreement_aborts(self):
        cell = SMOKE[1]
        with self.assertRaises(RuntimeError):
            list(
                play(
                    cell,
                    1,
                    Local(cell),
                    Guard(),
                    parser=Mock(wraps=wire, parse_register=lambda s, k: [0] * k),
                )
            )

    def test_billing_refuses_before_dispatch(self):
        backend = Mock()
        backend.input_bound.return_value = 500
        with self.assertRaises(ValueError):
            Guard(751)
        with self.assertRaises(LimitError):
            Guard(spent="749.99999").call(backend, Request("score", (), 48))
        backend.answer.assert_not_called()

    def test_suppress_retries_after_bad_usage_or_model(self):
        for reply in (Reply("x", 11, 2), Reply("x", 1, 49), Reply("x", 1, 2, "other")):
            backend = Mock()
            backend.input_bound.return_value = 10
            backend.answer.return_value = reply
            meter = Guard(model_id="gpt-6-luna")
            for _ in range(2):
                with self.assertRaises(LimitError):
                    meter.call(backend, Request("score", (), 48))
            backend.answer.assert_called_once()

    def test_usage_and_sizing(self):
        u = Usage()
        u.add(100000, 20000)
        self.assertEqual(u.cost, Decimal("0.02"))
        u.add(300000, 4000)
        self.assertEqual(u.cost, Decimal("0.083"))
        with self.assertRaises(ValueError):
            u.add(1050000, 1)
        size = measure(len, periods=2, seeds=(0,))
        self.assertEqual(size["no_retry"]["calls"], 320)
        self.assertEqual(size["every_hard_period_retried"]["calls"], 448)


class AnalysisTests(unittest.TestCase):
    def test_paired_and_peak(self):
        self.assertEqual(paired([0] * 10)["sign_flip_tail"], 1)
        self.assertEqual(paired([1] * 10)["sign_flip_tail"], 2 / 1024)
        self.assertTrue(profile([0, 3, 4, 3, 2, 1, 1, 0], 4)["at_d"])
        self.assertTrue(profile([0, 1, 2, 3, 4, 3, 1, 0], 7)["at_d"])
        self.assertFalse(profile([0, 4, 3, 3, 2, 1, 1, 0], 4)["at_d"])
        for v in ([0, 4, 4, 3, 2, 1, 1, 0], [0, 4, 2, 3, 2, 1, 1, 0], list(range(8))):
            self.assertFalse(profile(v, 4)["at_d"])

    @unittest.skipUnless(find_spec("numpy"), "NumPy optional")
    def test_hold_out_whole_seeds(self):
        data = [[([s, i], [s + i, i]) for i in (0, 1)] for s in range(5)]
        result = probe(data, 12)
        self.assertEqual(result["held_out"], 10)
        self.assertEqual(result["r2"], 1.0)
        self.assertEqual(result["regime_accuracy"], 1.0)
        self.assertIsNone(probe(data[:1], 12)["mae"])

    def test_replay_and_mutation(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "smoke"
            result = write_run(p, SMOKE, 5, inject=True)
            self.assertEqual(result["log_sha256"], SMOKE_HASH)
            self.assertEqual(audit(p, SMOKE_HASH)["test_double_calls"], 27)
            with self.assertRaises(FileExistsError):
                write_run(p, SMOKE, 5, inject=True)
            with self.assertRaises(ValueError):
                audit(p, "f" * 64)
            log = p / "steps.jsonl"
            altered = log.read_bytes().replace(b'"alive":true', b'"alive":false', 1)
            log.write_bytes(altered)
            m = p / "manifest.json"
            manifest = json.loads(m.read_bytes())
            manifest["log_sha256"] = sha256(altered).hexdigest()
            m.write_text(encode(manifest))
            with self.assertRaisesRegex(ValueError, "record mismatch"):
                audit(p, manifest["log_sha256"])


class ContractTests(unittest.TestCase):
    def test_official_structure(self):
        self.assertEqual(check_wire(), {"accepted": 4150, "rejected": 514})
        a = '{"closes":[0,1,255],"regime":0}'
        self.assertEqual(readout(a + "\n", 3), (0, 1, 255, 0))
        for invalid in (
            a + "\n\n",
            a + " ",
            a + "\r\n",
            " " + a,
            a.replace("closes", "close"),
        ):
            with self.assertRaises(WireError):
                readout(invalid, 3)
        with self.assertRaises(WireError):
            readout(a, 6)

    def test_hidden_state_does_not_drive_retry(self):
        class Offset(Local):
            def answer(self, req):
                r = super().answer(req)
                if req.phase == "score":
                    d = json.loads(r.raw)
                    for i, v in enumerate((1, -1)):
                        d["closes"][i] = (d["closes"][i] + v) % 256
                    return replace(r, raw=encode(d))
                return r

        cell = SMOKE[1]
        rows = list(play(cell, 2, Offset(cell), Guard()))
        for row in rows:
            self.assertEqual(len(row["attempts"]), 1)
            self.assertTrue(row["attempts"][0]["gate_ok"])
            self.assertTrue(row["regime"])
            self.assertFalse(row["balances"])
            self.assertFalse(row["exact"])

    def test_rejected_correct_readout_is_scored_separately(self):
        class WrongCarry(Local):
            def answer(self, req):
                a = super().answer(req)
                if req.phase == "memory":
                    d = json.loads(a.raw)
                    d["register"][1] = (d["register"][1] + 1) % 256
                    return replace(a, raw=encode(d))
                return a

        cell = SMOKE[1]
        row = list(play(cell, 1, WrongCarry(cell), Guard()))[0]
        self.assertEqual([a["gate_ok"] for a in row["attempts"]], [False, False])
        self.assertTrue(row["exact"])
        self.assertFalse(row["terminal"])

    def test_full_cardinality_by_independent_variation(self):
        for t, q in POOLS.items():
            size = 24 // q
            base = document(65, 5, t)
            for j in range(q):
                for b in (0, 1):
                    for v in range(256):
                        signed = (v + 128) % 256 - 128
                        rows = tuple(
                            tuple((i, signed if i == size * j else 0) for i, _ in row)
                            for row in base.lines
                        )
                        d = replace(base, flip=b, lines=rows)
                        state = update((0,) * (q + 1), d, t)
                        self.assertEqual(
                            state, tuple(v if i == j else 0 for i in range(q)) + (b,)
                        )
            continuation = document(29, 37, t)
            first, second = (update((0,) * q + (b,), continuation, t) for b in (0, 1))
            self.assertEqual(grade(first, second)["regime"], False)
            self.assertNotEqual(first[:-1], second[:-1])

    def test_sum_preserved_even_below_threshold(self):
        for q in (3, 6):
            for k in WIDTHS:
                for value in range(256):
                    s = tuple((value * i + 1) % 256 for i in range(1, q + 1)) + (
                        value % 2,
                    )
                    r = encode_state(s, k)
                    self.assertEqual(len(r), k)
                    self.assertEqual(r[0], s[-1])
                    self.assertEqual(sum(r[1:]) % 256, sum(s[:-1]) % 256)
                    if k > q:
                        self.assertEqual(r[1 : q + 1], s[:-1])

    def test_no_hidden_raw_carry(self):
        class Spaces(Instrument):
            def answer(self, req):
                a = super().answer(req)
                if req.phase == "memory":
                    return replace(
                        a, raw=json.dumps(json.loads(a.raw), indent=4) + "\n"
                    )
                return a

        cell = ("A", "wipe", "hard", 3, 7)
        backend = Spaces(cell)
        rows = list(play(cell, 2, backend, Guard()))
        req = [r for r in backend.requests if r.phase == "score"][1]
        self.assertEqual(len(req.messages), 2)
        self.assertEqual(
            req.messages[1][1].splitlines()[0], wire.carry_forward(rows[0]["register"])
        )
        self.assertNotIn("attest", req.messages[1][1])
        self.assertNotIn("closes", req.messages[1][1].splitlines()[0])

    def test_narrow_collisions_share_verdict(self):
        for t, q in POOLS.items():
            d = document(8, 6, t)
            one = (1, 0) + (0,) * (q - 2) + (0,)
            other = (0, 1) + (0,) * (q - 2) + (0,)
            r = encode_state(one, 2)
            self.assertEqual(r, encode_state(other, 2))
            y = update(one, d, t)
            z = update(other, d, t)
            self.assertNotEqual(y, z)
            for v in (y, z):
                self.assertTrue(passes(r, d.render(BASE), v, encode_state(v, 2)))


if __name__ == "__main__":
    unittest.main()
