import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import wire
from ledger import DEMO
from replay import audit
from runner import Reply
from sponsor import Pending, digest, protocol_lock, sponsor_run


class JournalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.job = Path(temp.name) / "trial"
        self.stub = Mock()
        self.stub.input_bound.return_value = 100
        self.stub.answer.return_value = Reply("bad", 90, 1, "stub")
        self.plan = dict(
            stage="smoke",
            alphabet=DEMO,
            model_id="stub",
            parser_revision="offline-test",
        )
        self.kw = dict(
            **self.plan,
            adapter_factory=lambda: self.stub,
            parser=wire,
            expected_lock=digest(protocol_lock(**self.plan)),
        )

    def test_recovery_at_known_boundary(self):
        self.stub.input_bound.side_effect = [
            100,
            TimeoutError("failed before dispatch"),
        ]
        with self.assertRaises(TimeoutError):
            sponsor_run(self.job, **self.kw)
        self.stub.answer.assert_called_once()
        self.stub.input_bound.side_effect = None
        result = sponsor_run(self.job, **self.kw)
        self.assertEqual(self.stub.answer.call_count, 3)
        self.assertEqual(result["usage"]["calls"], 3)
        self.assertEqual(result["usage"]["inputs"], 270)
        summary = audit(
            self.job / "smoke" / "complete",
            result["log_sha256"],
            model="stub",
            parser=wire,
        )
        self.assertEqual(summary["rows"], 2)
        with self.assertRaises(FileExistsError):
            sponsor_run(self.job, **self.kw)
        self.assertEqual(self.stub.answer.call_count, 3)

    def test_ambiguous_timeout_is_not_reissued(self):
        self.stub.answer.side_effect = TimeoutError("provider status unknown")
        with self.assertRaises(TimeoutError):
            sponsor_run(self.job, **self.kw)
        self.stub.answer.side_effect = None
        with self.assertRaises(Pending):
            sponsor_run(self.job, **self.kw)
        self.stub.answer.assert_called_once()
        self.assertFalse((self.job / "smoke" / "complete").exists())

    def test_lock_and_approval(self):
        for kw in (dict(self.kw, expected_lock="0" * 64), dict(self.kw, stage="sweep")):
            with self.assertRaises(ValueError):
                sponsor_run(self.job, **kw)
        self.stub.answer.assert_not_called()

    def test_no_fresh_budget_on_restart(self):
        self.stub.input_bound.side_effect = [100, TimeoutError()]
        with self.assertRaises(TimeoutError):
            sponsor_run(self.job, spent=100, **self.kw)
        with self.assertRaises(ValueError):
            sponsor_run(self.job, spent=0, **self.kw)
        self.stub.answer.assert_called_once()

    def test_wrong_model_is_not_repeated(self):
        self.stub.answer.return_value = Reply("x", 1, 1, "wrong")
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                sponsor_run(self.job, **self.kw)
        self.stub.answer.assert_called_once()


class SmokeTests(unittest.TestCase):
    def test_no_calibration_on_practice_usage(self):
        from smoke_report import smoke_report

        with self.assertRaises(ValueError):
            smoke_report("unused", "unused", model="synthetic", counter=len)

    def test_smoke_to_cost_pipeline_offline(self):
        from dataclasses import replace
        from unittest.mock import patch

        from measure import measure
        from runner import SMOKE, Local
        from smoke_report import smoke_report

        class Fixture(Local):
            def input_bound(self, req):
                return 100000

            def answer(self, req):
                reply = super().answer(req)
                count = (
                    12
                    + len(req.messages[0][1])
                    + sum(4 + len(t) for _, t in req.messages[1:])
                )
                return replace(
                    reply,
                    inputs=count,
                    outputs=min(req.cap, len(reply.raw)),
                    model="stub-only",
                )

        def short_projection(counter, **options):
            return measure(counter, periods=3, seeds=(0,), **options)

        checks = iter(SMOKE)
        lock = protocol_lock("smoke", DEMO, "stub-only", "example")
        with tempfile.TemporaryDirectory() as root:
            result = sponsor_run(
                root,
                stage="smoke",
                adapter_factory=lambda: Fixture(next(checks)),
                parser=wire,
                alphabet=DEMO,
                model_id="stub-only",
                parser_revision="example",
                expected_lock=digest(lock),
            )
            with patch("smoke_report.measure", short_projection):
                report = smoke_report(
                    Path(root) / "smoke" / "complete",
                    result["log_sha256"],
                    model="stub-only",
                    parser=wire,
                    counter=len,
                )
            self.assertEqual(report["review_flags"], [])
            self.assertEqual(report["practice_usage"]["calls"], 25)
            self.assertEqual(report["input_multiplier"], 1)
            self.assertEqual([t["exact"] for t in report["practice"]], [5, 5])
            self.assertEqual(report["sweep_estimate"]["initial_extractions"], 192)
