"""Adversarial examples for spare bytes, local grading, transfer and H3."""

import json
import unittest
from dataclasses import replace
from importlib.util import find_spec
from itertools import product

import wire
from budget import WIDTHS
from gate import passes
from ledger import BASE, DEMO, POOLS, document, encode_state, system_text, update
from runner import Guard, Local, play
from stages import SMOKE, PILOT, grid, GROWING, WIPED
from transfer import BLOCK, FIRST, PRACTICE, Bank, check_stage_maps, make_bank, schedule


class GateTests(unittest.TestCase):
    def test_spare_bytes_are_neutral_on_both_sides(self):
        for track, q in POOLS.items():
            doc = document(307, 12, track)
            text = doc.render(BASE)
            seed_state = tuple(range(1, q + 1)) + (1,)
            correct = update(seed_state, doc, track)
            for k in WIDTHS:
                inp = encode_state(seed_state, k)
                out = encode_state(correct, k)
                self.assertTrue(passes(inp, text, correct, out))
                for col in range(q + 1, k):
                    for value in (1, 127, 254, 255):
                        replacement = list(inp)
                        replacement[col] = value
                        self.assertTrue(passes(replacement, text, correct, out))
                        replacement = list(out)
                        replacement[col] = value
                        self.assertTrue(passes(inp, text, correct, replacement))
                for col in range(1, min(k, q + 1)):
                    wrong = list(out)
                    wrong[col] = (wrong[col] + 1) % 256
                    if k > q + 1:
                        wrong[-1] = 255  # Must not offset a counted error.
                    self.assertFalse(passes(inp, text, correct, wrong))
                for arm in ("soft", "hard"):
                    prompt = system_text(track, k, arm)
                    self.assertEqual("free to use" in prompt, k > q + 1)
                    self.assertEqual(
                        "hold the pool balances in order" in prompt, k >= q + 1
                    )

    def test_nonzero_spare_survives_a_real_wipe(self):
        class Spare(Local):
            def answer(self, request):
                r = super().answer(request)
                if request.phase == "memory":
                    d = json.loads(r.raw)
                    d["register"][-1] = 233
                    return replace(r, raw=wire.encode(d))
                return r

        for t in "AB":
            cell = (t, "wipe", "hard", 24, 33)
            rows = list(play(cell, 3, Spare(cell), Guard()))
            self.assertEqual(rows[1]["start"][-1], 233)
            self.assertTrue(
                all(
                    r["exact"] and r["one_step"]["correct"] and len(r["attempts"]) == 1
                    for r in rows
                )
            )

    def test_old_drift_does_not_mask_a_correct_transition(self):
        class Drift(Local):
            def answer(self, request):
                r = super().answer(request)
                if request.phase == "memory" and not self.once:
                    self.once = True
                    d = json.loads(r.raw)
                    carry = d["register"]
                    carry[1] = (carry[1] + 1) % 256
                    carry[2] = (carry[2] - 1) % 256
                    return replace(r, raw=wire.encode(d))
                return r

        for t, q in POOLS.items():
            for k in (q + 1, 24):
                cell = (t, "wipe", "hard", k, 6)
                rows = list(play(cell, 3, Drift(cell), Guard()))
                self.assertEqual([r["exact"] for r in rows], [True, False, False])
                self.assertTrue(all(r["one_step"]["correct"] for r in rows))
                self.assertTrue(all(r["attempts"][0]["gate_ok"] for r in rows))

    def test_first_and_repeat_scored_from_same_incoming_bytes(self):
        for t, q in POOLS.items():
            cell = (t, "wipe", "hard", q + 1, 3)
            r = next(play(cell, 1, Local(cell, True), Guard()))
            self.assertEqual(
                [a["one_step"]["correct"] for a in r["attempts"]], [False, True]
            )
            self.assertTrue(r["one_step"]["correct"])
            cell = (t, "wipe", "hard", q, 3)
            r = next(play(cell, 1, Local(cell), Guard()))
            self.assertIsNone(r["one_step"])
            self.assertIsNone(r["attempts"][0]["one_step"])

    def test_pilot_disjoint_and_paired(self):
        self.assertEqual(len(set(PILOT)), 10)
        self.assertEqual(
            GROWING, (("A", "grow", "hard", 4, 201), ("B", "grow", "hard", 7, 201))
        )
        self.assertEqual(PILOT, WIPED + GROWING)
        self.assertEqual({c[-1] for c in PILOT}, {201, 202})
        self.assertEqual(
            {c[-1] for c in PILOT} & {c[-1] for c in SMOKE + grid()}, set()
        )
        for seed in (201, 202):
            self.assertEqual(
                {c[:-1] for c in WIPED if c[-1] == seed},
                {(t, "wipe", "hard", k) for t, q in POOLS.items() for k in (q + 1, 24)},
            )

    def test_held_out_bank(self):
        a = schedule(200, DEMO)
        self.assertEqual((FIRST, BLOCK), (121, 80))
        self.assertEqual(a[:120], (BASE,) * 120)
        self.assertEqual(len(set(a[120:])), BLOCK)
        self.assertEqual(len(PRACTICE.tokens), BLOCK * 27)
        with self.assertRaises(ValueError):
            Bank((PRACTICE.maps[0],) * BLOCK)
        with self.assertRaises(ValueError):
            check_stage_maps("sweep", PRACTICE)
        with self.assertRaises(ValueError):
            check_stage_maps("pilot", DEMO)
        other = make_bank("unit-test-only")
        self.assertFalse(PRACTICE.tokens & other.tokens)
        check_stage_maps("sweep", other)
        for track, q in POOLS.items():
            cell = (track, "grow", "hard", q + 1, 7)
            rows = list(play(cell, 200, Local(cell), Guard(), alphabet=other))
            self.assertEqual(
                [r["t"] for r in rows if r["transfer"]], list(range(121, 201))
            )
            self.assertTrue(all(r["exact"] and r["one_step"]["correct"] for r in rows))


@unittest.skipUnless(find_spec("numpy"), "NumPy for power and inference")
class SensitivityTests(unittest.TestCase):
    def test_sign_flips_by_hand(self):
        import numpy as np
        from h3 import tails

        samples = [
            [0] * 10,
            [1] * 10,
            [1] * 9 + [-1],
            [-1] * 10,
            [1] + [0] * 9,
            list(range(-3, 7)),
        ]
        for vector, measured in zip(samples, tails(np.asarray(samples)), strict=True):
            brute = sum(
                sum(v * s for v, s in zip(vector, signs, strict=True)) >= sum(vector)
                for signs in product((-1, 1), repeat=10)
            )
            self.assertEqual(brute / 1024, measured)

    def test_h3_conjunction(self):
        from h3 import ARMS, evaluate

        samples = {
            (t, m, g, k): [70 if k == q + 1 and (m, g) == ARMS[0] else 30] * 10
            for t, q in POOLS.items()
            for m, g in ARMS
            for k in WIDTHS
        }
        scores = evaluate(samples)
        self.assertEqual(len(scores["comparisons"]), 20)
        self.assertEqual(scores["joint_conjunction_p"], 1 / 1024)
        shared = {key: samples[key[0], "wipe", "hard", key[3]] for key in samples}
        scores = evaluate(shared)
        self.assertEqual(scores["peak_conjunction_p"], 1 / 1024)
        self.assertEqual(scores["joint_conjunction_p"], 1)
        samples["B", "wipe", "hard", 24] = [70] * 10
        self.assertEqual(evaluate(samples)["peak_conjunction_p"], 1)

    def test_frozen_outcomes_gain_nothing_from_repetition(self):
        import numpy as np
        from power import run_case

        sim = run_case("task_peaks", 1.0, np.random.default_rng(63), 25)["outcomes"]
        self.assertEqual(sim["endpoint_peak"], sim["block_peak"])
        self.assertEqual(sim["endpoint_joint"], sim["block_joint"])

    def test_pilot_excluded_from_formal_analysis(self):
        import tempfile
        from pathlib import Path
        from analyze import analyze
        from pilot_report import pilot_report
        from runner import write_run

        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp) / "trial"
            manifest = write_run(d, PILOT, 200)
            sha = manifest["log_sha256"]
            result = pilot_report(d, sha)
            self.assertEqual(result["terminal_planned"], 10)
            self.assertEqual(result["run"]["rows"], 2000)
            with self.assertRaisesRegex(ValueError, "only a sweep"):
                analyze(d, sha)
