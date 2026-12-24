"""Offline acceptance tests for the pre-pilot decision rule."""

from decimal import Decimal
from importlib.util import find_spec
import unittest

from analyze import paired
from budget import WIDTHS
from decision import choose, read_fraction, planning_power
from ledger import POOLS, document, update
from measure import measure
from pilot_report import carry_path, estimates
from sponsor import SweepPlan, protocol_lock
from stages import grid, identify, SMOKE, PILOT, GROWING, CANDIDATES
from transfer import DEMO, make_bank


class CarryTests(unittest.TestCase):
    def rows(self):
        # A correct readout at the first period has a bad outgoing balance.
        # The second period updates the wrong carry perfectly and alters all spares.
        # The third returns to the true state via an incorrect local transition.
        truth = (0, 0, 0, 0)
        incoming = (0,) * 24
        for t in range(1, 5):
            doc = document(201, t - 1, "A")
            truth = update(truth, doc, "A")
            local = update((*incoming[1:4], incoming[0] % 2), doc, "A")
            outgoing = [local[-1], *local[:-1]] + [t] * 20
            if t == 1:
                outgoing[1] = (outgoing[1] + 1) % 256
            if t == 3:
                outgoing[:4] = [truth[-1], *truth[:-1]]
            if t == 4:
                outgoing = None
            yield dict(
                t=t,
                cell=("A", "wipe", "hard", 24, 201),
                truth=truth,
                start=incoming,
                register=outgoing,
                exact=True,
                one_step={"correct": True},
            )
            incoming = outgoing

    def test_own_register_and_post_loss_accounting(self):
        rows = list(self.rows())
        self.assertEqual(carry_path(rows[:1])["transition_errors"], 1)
        result = carry_path(rows[:2])
        self.assertEqual((result["transition_errors"], result["reached"]), (1, 2))
        self.assertEqual(result["wrong_starts"], 1)
        result = carry_path(rows)
        self.assertEqual(
            result,
            dict(
                reached=4,
                transition_errors=3,
                post_loss_errors=2,
                first_loss=1,
                at_risk=1,
                wrong_starts=2,
                recoveries=1,
            ),
        )

    def test_regime_byte_is_checked_exactly_and_input_uses_parity(self):
        rows = list(self.rows())
        r = rows[1]
        r["start"][0] += 2
        self.assertEqual(carry_path(rows[:2])["transition_errors"], 1)
        r["register"][0] += 2
        self.assertEqual(carry_path(rows[:2])["transition_errors"], 2)

    def test_material_difference_and_first_loss_censoring(self):
        r = estimates(1, 400, 1, 205)
        self.assertAlmostEqual(r["smoothed_hazard"], 1.5 / 401)
        self.assertAlmostEqual(r["first_loss_hazard"], 1.5 / 206)
        self.assertAlmostEqual(r["terminal_survival"], (1 - 1.5 / 401) ** 200)
        self.assertTrue(r["material_disagreement"])
        self.assertFalse(estimates(0, 400, 0, 400)["material_disagreement"])
        for counts in [(0, 400, 1, 220), (3, 400, 2, 400), (1, 20, 1, 40)]:
            with self.assertRaises(ValueError):
                estimates(*counts)


class SeedTests(unittest.TestCase):
    def test_fresh_paired_seeds_with_one_stage_at_a_time(self):
        practice = {r[-1] for r in SMOKE + PILOT}
        for n in CANDIDATES:
            settings = grid(n)
            self.assertEqual(identify(settings, 200), "sweep")
            self.assertEqual({r[-1] for r in settings}, set(range(n)))
            self.assertFalse(set(range(n)) & practice)
            self.assertEqual(len(set(settings)), 64 * n)
        with self.assertRaises(ValueError):
            grid(40)
        bank = make_bank("only for a test")
        with self.assertRaises(ValueError):
            protocol_lock("sweep", bank, "m", "v")
        with self.assertRaises(ValueError):
            SweepPlan(10, "a" * 63, "b" * 64, "c" * 64)
        plan = SweepPlan(30, "a" * 64, "b" * 64, "c" * 64)
        with self.assertRaises(ValueError):
            protocol_lock("smoke", DEMO, "m", "v", sweep_plan=plan)
        r = protocol_lock("sweep", bank, "m", "v", sweep_plan=plan)
        self.assertEqual(r["sweep_plan"]["seed_count"], 30)

    def test_choice_at_the_exact_cost_and_power_cutoffs(self):
        rows = {
            10: dict(retry_usd="110", joint_power=0.79975),
            20: dict(retry_usd="600", joint_power=0.8),
            30: dict(retry_usd="620", joint_power=0.95),
        }

        def decide(cost, hold=False):
            return choose(rows, spent=Decimal(cost), limit=Decimal(750), hold=hold)

        out = decide("30")
        self.assertEqual(out["proposal"], 20)
        self.assertFalse(out["approval_granted"])
        self.assertTrue(out["candidates"]["20"]["affordable"])
        self.assertIsNone(decide("30", True)["proposal"])
        out = decide("30.000001")
        self.assertEqual(out["status"], "power shortfall")
        self.assertIsNone(out["proposal"])
        self.assertEqual(out["largest_affordable_for_discussion"], 10)
        self.assertEqual(decide("750")["status"], "no size fits")
        rows[10]["joint_power"] = 0.85
        self.assertEqual(decide("0")["proposal"], 10)

    def test_lower_observed_share_and_no_wiped_credit(self):
        data = [
            dict(cell=c, usage=dict(inputs=1000, cached_tokens=x))
            for c, x in zip(GROWING, (943, 901), strict=True)
        ]
        self.assertEqual(read_fraction(data), Decimal(".851"))
        data[0]["usage"]["cached_tokens"] = 20
        self.assertEqual(read_fraction(data), 0)
        with self.assertRaises(ValueError):
            read_fraction(data[:1])
        for memory in ("wipe", "grow"):
            m = measure(
                lambda s: len(s) * 4,
                cells=(("A", memory, "hard", 4),),
                periods=4,
                seeds=(0,),
                planning_share=Decimal(".85"),
            )
            for scenario in m["pilot_based"].values():
                self.assertEqual(scenario["cached_tokens"] > 0, memory == "grow")
                self.assertEqual(
                    scenario["uncached_tokens"]
                    + scenario["cached_tokens"]
                    + scenario["cache_write_tokens"],
                    scenario["inputs"],
                )


@unittest.skipUnless(find_spec("numpy"), "NumPy for trial design")
class InformationTests(unittest.TestCase):
    @staticmethod
    def groups(errors=0):
        return [
            dict(
                track=t,
                width=w,
                runs=2,
                memory="wipe",
                **(
                    estimates(errors, 400, min(errors, 1), 250)
                    if errors and w == q + 1
                    else estimates(0, 400, 0, 400)
                ),
            )
            for t, q in POOLS.items()
            for w in (q + 1, 24)
        ]

    def test_shared_threshold_and_independent_wide_anchors(self):
        from absorbing import profile

        p = profile((0.70, 0.54), 0.20, (0.61, 0.19))
        for i, (q, peak, wide) in enumerate(((3, 0.70, 0.61), (6, 0.54, 0.19))):
            j = WIDTHS.index(q + 1)
            self.assertTrue((p[i, :2, :j] == 0).all())
            self.assertTrue((p[i, :2, j] == peak).all())
            self.assertTrue((p[i, 1, j:] == peak).all())
            self.assertTrue((p[i, 2:] == 0.50).all())
            self.assertAlmostEqual(p[i, 0, j + 1], peak - 0.20)
            self.assertAlmostEqual(p[i, 0, -1], wide)

    def test_three_gaps_and_floor(self):
        s = planning_power(self.groups(1), n=12)
        self.assertEqual(s["planning_gap_pp"], 20)
        self.assertEqual(set(s["by_gap_pp"]), {"10", "20", "30"})
        for gap, r in s["by_gap_pp"].items():
            self.assertTrue(r["feasible"])
            self.assertEqual(set(r["estimates"]), {"10", "20", "30"})
            a = r["assumed_terminal_rates"][0][0]
            self.assertAlmostEqual(a[2] - a[3], int(gap) / 100)
            self.assertAlmostEqual(a[-1], (1 - 0.5 / 401) ** 200)
        self.assertEqual(s, planning_power(self.groups(1), n=12))
        borderline = planning_power(self.groups(2), n=2)["by_gap_pp"]
        self.assertFalse(borderline["30"]["feasible"])
        self.assertTrue(borderline["20"]["feasible"])
        with self.assertRaisesRegex(ValueError, "accuracy floor"):
            planning_power(self.groups(3), n=2)

    def test_exact_sign_counts_to_30_and_paired_endpoint(self):
        import numpy as np
        from h3 import exact_tail, tails

        for n in (10, 20, 30):
            self.assertEqual(exact_tail([1] * n), 1 / 2**n)
            self.assertEqual(exact_tail([-1] + [1] * (n - 1)), (1 + n) / 2**n)
            self.assertEqual(exact_tail([0] * (n - 1) + [1]), 0.5)
            self.assertEqual(exact_tail([0] * n), 1)
            self.assertEqual(paired([-1 / 16] * n)["sign_flip_tail"], 2 / 2**n)
        x = np.random.default_rng(72).integers(-320, 321, size=(100, 10))
        np.testing.assert_array_equal(tails(x), [exact_tail(r) for r in x])

    def test_absorbing_block_is_nested_and_endpoint_preserved(self):
        import numpy as np
        from absorbing import first_loss_hits

        u = (np.arange(10000) + 0.5) / 10000
        p = np.full_like(u, 0.4)
        early = first_loss_hits(p, u)
        late = first_loss_hits(p, u, 3)
        self.assertEqual((early == 80).sum(), 4000)
        np.testing.assert_array_equal(early == 80, late == 80)
        self.assertTrue((late >= early).all())
        self.assertTrue((first_loss_hits(p * 0, u) == 0).all())
