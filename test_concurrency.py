"""No network. Use private temporary journals and injected, in-memory clients."""

import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import wire
from chat_transport import ChatTransport, parameters
from ledger import DEMO, encode_state, mock_answer
from pilot_report import pilot_report
from replay import audit
from runner import ATTEST, CAPS, LimitError, Reply, Request
from spending import SharedBudget, StreamMeter, charge, controller
from sponsor import digest, protocol_lock, sponsor_run, SweepPlan
from transfer import PRACTICE, make_bank


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.create = self.client.with_options.return_value.chat.completions.create
        self.save = Mock()
        self.transport = ChatTransport(self.client, lambda p: 200, self.save)
        self.req = Request("attest", (("user", ATTEST),), 8)
        self.data = dict(
            model="tag",
            service_tier="default",
            choices=[dict(finish_reason="stop", message=dict(content='{"attest":1}'))],
            usage=dict(prompt_tokens=120, completion_tokens=6, total_tokens=126),
        )
        self.create.return_value.model_dump.return_value = self.data

    def test_exact_chat_wire(self):
        for name, cap in CAPS.items():
            request = Request(name, self.req.messages, cap)
            body = parameters(request)
            self.assertEqual(body["max_completion_tokens"], cap)
            self.assertEqual(body["reasoning_effort"], "none")
            self.assertNotIn("max_output_tokens", body)
            self.assertNotIn("tools", body)
            self.assertFalse(body["store"])
            self.assertEqual(
                body["prompt_cache_options"], {"mode": "implicit", "ttl": "30m"}
            )
        self.assertEqual(
            self.transport.answer(self.req), Reply('{"attest":1}', 120, 6, "tag")
        )
        self.client.with_options.assert_called_once_with(max_retries=0)
        self.create.assert_called_once_with(**parameters(self.req))
        self.save.assert_called_once()

    def test_no_widening_8_to_16(self):
        with self.assertRaises(ValueError):
            parameters(Request("attest", (), 16))
        self.create.side_effect = RuntimeError("simulated provider refusal")
        with self.assertRaises(RuntimeError):
            self.transport.answer(self.req)
        self.assertEqual(self.create.call_count, 1)

    def test_missing_finish_billing_reasoning_and_tier(self):
        for change in (
            dict(choices=[dict(finish_reason=None)]),
            dict(service_tier="fast"),
            dict(usage=dict(self.data["usage"], total_tokens=75)),
            dict(
                usage=dict(
                    self.data["usage"],
                    completion_tokens_details={"reasoning_tokens": 2},
                )
            ),
            dict(
                usage=dict(
                    self.data["usage"],
                    prompt_tokens_details={"cache_write_tokens": 121},
                )
            ),
        ):
            self.create.return_value.model_dump.return_value = dict(self.data, **change)
            with self.assertRaises(RuntimeError):
                self.transport.answer(self.req)


class ArithmeticDouble:
    """Uses only the message sequence and visible instructions."""

    def __init__(self, barrier=None):
        self.barrier = barrier
        self.calls = 0

    def input_bound(self, r):
        return 1000

    def answer(self, r):
        self.calls += 1
        if self.calls == 1 and self.barrier is not None:
            self.barrier.wait(timeout=8)
        description = r.messages[0][1]
        track = "A" if "form 3 pools" in description else "B"
        k = int(description.split("]} of ")[-1].split(" integer bytes")[0])
        if r.phase == "score":
            source = next(
                x
                for role, x in reversed(r.messages)
                if role == "user" and x.startswith('{"register":')
            )
            data = mock_answer(source, track, k)
        elif r.phase == "memory":
            q = json.loads(r.messages[-2][1])
            data = dict(register=encode_state((*q["closes"], q["regime"]), k))
        else:
            data = dict(attest=1)
        return Reply(wire.encode(data), 100, 4, "test-double")


def execute(root, stage="smoke", workers=1, factory=ArithmeticDouble, **options):
    alpha = {"smoke": DEMO, "pilot": PRACTICE}.get(stage)
    if alpha is None:
        alpha = make_bank("test-only")
    args = dict(
        stage=stage,
        model_id="test-double",
        alphabet=alpha,
        parser_revision="test-parser",
    )
    if stage == "sweep":
        args["sweep_plan"] = options.pop("sweep_plan", None) or SweepPlan(
            10, "c" * 64, options.get("approved_smoke"), options.get("approved_pilot")
        )
    return sponsor_run(
        root,
        workers=workers,
        adapter_factory=factory,
        parser=wire,
        expected_lock=digest(protocol_lock(**args)),
        **args,
        **options,
    )


class ConcurrencyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_two_parallel_trajectories_identical_to_serial(self):
        alone = execute(self.root / "a")
        barrier = threading.Barrier(2)
        both = execute(
            self.root / "b", workers=2, factory=lambda: ArithmeticDouble(barrier)
        )
        self.assertEqual(both, alone)
        self.assertEqual(both["usage"]["calls"], 25)
        result = audit(
            self.root / "b" / "smoke" / "complete",
            alone["log_sha256"],
            parser=wire,
            model="test-double",
        )
        self.assertEqual(result["rows"], 10)

    def test_input_limit_checked_before_dispatch(self):
        class LongInput(ArithmeticDouble):
            def input_bound(self, request):
                return 922_001

        backend = LongInput()
        with self.assertRaisesRegex(ValueError, "model window"):
            execute(self.root, factory=lambda: backend)
        self.assertEqual(backend.calls, 0)

    def test_corrupted_prior_usage_prevents_new_dispatch(self):
        first = execute(self.root)
        with closing(sqlite3.connect(self.root / "journal.sqlite")) as db, db:
            db.execute("UPDATE events SET inputs=1 WHERE cell=0 AND ordinal=1")
        factory = Mock()
        with self.assertRaisesRegex(RuntimeError, "integrity failure"):
            execute(
                self.root, "pilot", factory=factory, approved_smoke=first["log_sha256"]
            )
        factory.assert_not_called()

    def test_shared_reservations_close_race(self):
        # Exactly one worst-case request fits. A second must not start while
        # the first reservation is in flight or after the full amount is spent.
        started = threading.Event()
        release = threading.Event()
        second = threading.Event()
        attempts = []

        class Hold:
            def input_bound(self, r):
                if started.is_set():
                    second.set()
                return 100

            def answer(self, r):
                attempts.append(r.phase)
                started.set()
                if not release.wait(timeout=8):
                    raise TimeoutError("test barrier")
                return Reply("ok", 100, 48, "tag")

        with closing(sqlite3.connect(":memory:", check_same_thread=False)) as db:
            b = SharedBudget(
                db,
                "smoke",
                dict(campaign="test"),
                limit=charge(100, 48),
                spent=0,
                stage_limit=None,
            )
            with ThreadPoolExecutor(max_workers=2) as pool:

                def invoke(i):
                    return StreamMeter(b, i, "tag").call(
                        Hold(), Request("score", (), 48)
                    )

                one = pool.submit(invoke, 0)
                self.assertTrue(started.wait(timeout=8))
                two = pool.submit(invoke, 1)
                self.assertTrue(second.wait(timeout=8))
                self.assertEqual(attempts, ["score"])
                release.set()
                one.result(timeout=8)
                with self.assertRaises(LimitError):
                    two.result(timeout=8)
            self.assertEqual(attempts, ["score"])
            self.assertEqual(b.charged, b.limit)
            self.assertEqual(b.reserved, 0)

    def test_separate_reviews_and_combined_spend(self):
        a = execute(self.root, workers=2)
        with self.assertRaises(ValueError):
            execute(self.root, "pilot")
        with self.assertRaises(ValueError):
            execute(self.root, "pilot", approved_smoke="a" * 64)
        with self.assertRaises(ValueError):
            execute(self.root, "sweep", approved_smoke=a["log_sha256"])
        b = execute(self.root, "pilot", 4, approved_smoke=a["log_sha256"])
        self.assertEqual(b["usage"]["calls"], 4000)
        self.assertEqual(b["prior_stage_usage"], a["usage"])
        self.assertEqual(Decimal(b["campaign_usd"]), 4025 * charge(100, 4))
        status = pilot_report(
            self.root / "pilot" / "complete",
            b["log_sha256"],
            model="test-double",
            parser=wire,
        )
        self.assertEqual(status["terminal_hits"], 10)
        with self.assertRaises(ValueError):
            execute(
                self.root,
                "sweep",
                approved_smoke=a["log_sha256"],
                approved_pilot="0" * 64,
            )
        # Simulate missing headroom without sending a single sweep request.
        with self.assertRaises(LimitError):
            execute(
                self.root,
                "sweep",
                approved_smoke=a["log_sha256"],
                approved_pilot=b["log_sha256"],
                stage_limit=0,
            )

    def test_limit_does_not_reset_at_stage_boundary(self):
        # Deliberately larger than any smoke reservation, but too little for a pilot.
        limit = "0.0006"
        a = execute(self.root, limit=limit)
        with self.assertRaises(LimitError):
            execute(self.root, "pilot", 1, approved_smoke=a["log_sha256"], limit=limit)
        with closing(sqlite3.connect(self.root / "journal.sqlite")) as db:
            count = db.execute("SELECT count(*) FROM events").fetchone()[0]
            self.assertGreater(count, 25)
            self.assertLessEqual(count * charge(100, 4), Decimal(limit))

    def test_only_one_controller(self):
        with controller(self.root):
            with self.assertRaises(OSError):
                with controller(self.root):
                    self.fail("second controller entered")

    def test_stage_budget_and_lock_bounds(self):
        for override in (
            dict(limit=751),
            dict(spent=-1),
            dict(stage_limit=-1),
            dict(workers=0),
        ):
            with self.assertRaises(ValueError):
                execute(self.root, **override)
        with self.assertRaises(ValueError):
            execute(self.root / "other", "pilot", approved_smoke="0" * 64)
