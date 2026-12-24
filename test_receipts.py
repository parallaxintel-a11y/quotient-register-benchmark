"""Exercise provider-shaped receipts through dispatch, settlement and replay offline."""

from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

import sponsor
import wire
from budget import reserve_price, Usage
from chat_transport import ChatTransport
from ledger import DEMO
from measure import measure
from replay import audit
from runner import CAPS, LimitError, Request
from smoke_report import smoke_report
from spending import Pending
from sponsor import SweepPlan, digest, protocol_lock
from test_concurrency import ArithmeticDouble, execute
from transfer import PRACTICE, make_bank


class ProviderDouble:
    """Route a scripted Chat response through the real adapter. No SDK or network."""

    def __init__(self, actions=None):
        self.actions = actions or {}
        self.saved = []
        self.counts = {}
        self.attempts = 0
        self.arithmetic = ArithmeticDouble()

    def factory(self):
        client = Mock()
        client.with_options.return_value.chat.completions.create.side_effect = self.send
        return ChatTransport(
            client, lambda body: 2000, lambda sha, response: self.saved.append(sha)
        )

    def send(self, **body):
        self.attempts += 1
        cap = body["max_completion_tokens"]
        phase = next(p for p, x in CAPS.items() if x == cap)
        history = tuple((m["role"], m["content"]) for m in body["messages"])
        track = "A" if "form 3 pools" in history[0][1] else "B"
        key = (track, phase)
        self.counts[key] = self.counts.get(key, 0) + 1
        action = self.actions.get((*key, self.counts[key]), "ok")
        text = self.arithmetic.answer(Request(phase, history, cap)).raw
        message = dict(content=text, refusal=None)
        finish = "stop"
        generated = 4
        if action == "length":
            # Intentionally return parseable text. The finish reason must win.
            finish = "length"
            generated = cap
        elif action in ("refusal", "filter"):
            message = dict(
                content=None, refusal="declined" if action == "refusal" else None
            )
            generated = 0
            if action == "filter":
                finish = "content_filter"
        elif action == "timeout":
            raise TimeoutError()
        inputs = 1800
        details = dict(cached_tokens=1200, cache_write_tokens=200)
        if action == "missing_write":
            details.pop("cache_write_tokens")
        if action == "overlap":
            details["cache_write_tokens"] = 601
        if action == "short":
            inputs = 302
            details = dict(cached_tokens=None, cache_write_tokens=None)
        usage = dict(
            prompt_tokens=inputs,
            completion_tokens=generated,
            total_tokens=inputs + generated,
            prompt_tokens_details=details,
        )
        data = dict(
            model="test-double",
            service_tier="default",
            choices=[dict(finish_reason=finish, message=message)],
            usage=None if action == "missing" else usage,
        )
        reply = Mock()
        reply.model_dump.return_value = data
        return reply


class ReceiptTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def replay(self, actions):
        double = ProviderDouble(actions)
        receipt = execute(self.root, factory=double.factory)
        folder = self.root / "smoke" / "complete"
        rows = [
            json.loads(line)
            for line in (folder / "steps.jsonl").read_bytes().splitlines()
        ]
        audit(folder, receipt["log_sha256"], parser=wire, model="test-double")
        self.assertEqual(receipt["usage"]["calls"], double.attempts)
        self.assertEqual(len(double.saved), double.attempts)
        with closing(sqlite3.connect(self.root / "journal.sqlite")) as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM events WHERE checksum IS NULL"
                ).fetchone()[0],
                0,
            )
        return rows, receipt

    def test_cutoff_even_with_valid_json_is_billed_and_retried_on_hard(self):
        rows, receipt = self.replay({("B", "score", 1): "length"})
        self.assertEqual(len(rows), 10)
        first, last = rows[5]["attempts"]
        self.assertEqual(first["syntax"], "score")
        self.assertFalse(first["gate_ok"])
        self.assertIsNone(first["predicted"])
        self.assertTrue(last["gate_ok"])
        self.assertTrue(rows[5]["exact"])
        u = receipt["usage"]
        self.assertEqual((u["calls"], u["outputs"]), (26, 25 * 4 + 48))
        self.assertEqual(u["uncached_tokens"], 26 * 400)
        self.assertEqual(u["cached_tokens"], 26 * 1200)
        self.assertEqual(u["cache_write_tokens"], 26 * 200)
        self.assertEqual(
            Decimal(u["standard_usd"]),
            (26 * Decimal("0.000077") + 148 * Decimal("0.0000005")),
        )

    def test_billed_null_refusal_and_filter_exhaust_hard_register(self):
        rows, bill = self.replay(
            {("B", "memory", 1): "refusal", ("B", "memory", 2): "filter"}
        )
        self.assertEqual(len(rows), 6)
        self.assertTrue(rows[-1]["terminal"])
        self.assertIsNone(rows[-1]["register"])
        a, b = rows[-1]["attempts"]
        self.assertEqual([a["syntax"], b["syntax"]], ["memory"] * 2)
        self.assertIsNone(a["calls"][-1]["raw"])
        self.assertEqual(b["calls"][-1]["finish_reason"], "content_filter")
        self.assertEqual(bill["usage"]["calls"], 19)
        self.assertEqual(bill["usage"]["outputs"], 17 * 4)

    def test_attestation_flags_without_second_soft_attempt(self):
        rows, receipt = self.replay(
            {("A", "attest", 1): "length", ("A", "attest", 2): "refusal"}
        )
        self.assertEqual(len(rows), 10)
        self.assertEqual(len(rows[0]["attempts"]), 1)
        self.assertEqual(rows[0]["attempts"][0]["syntax"], "attest")
        self.assertFalse(rows[0]["alive"])
        self.assertEqual(rows[0]["register"], rows[1]["start"])
        self.assertEqual(receipt["usage"]["calls"], 25)
        with patch(
            "smoke_report.measure",
            lambda counter, **kw: measure(counter, periods=2, seeds=(0,), **kw),
        ):
            rep = smoke_report(
                self.root / "smoke" / "complete",
                receipt["log_sha256"],
                model="test-double",
                parser=wire,
                counter=lambda s: len(s),
            )
        self.assertEqual(
            rep["attestation_review_events"],
            ["truncated attestation", "refused attestation"],
        )
        self.assertIn("truncated attestation", rep["review_flags"])
        self.assertEqual(rep["by_phase"]["attest"]["calls"], 5)
        self.assertEqual(rep["practice_usage"], receipt["usage"])

    def test_soft_refusal_terminates_only_affected_stream(self):
        rows, r = self.replay({("A", "score", 1): "refusal"})
        self.assertTrue(rows[0]["terminal"])
        self.assertEqual(rows[-1]["cell"][0], "B")
        self.assertEqual(r["usage"]["calls"], 11)

    def test_missing_usage_or_timeout_cannot_be_reissued(self):
        for action in ("timeout", "missing", "missing_write", "overlap"):
            with self.subTest(action=action):
                root = self.root / action
                d = ProviderDouble({("A", "score", 1): action})
                with self.assertRaises((TimeoutError, RuntimeError)):
                    execute(root, factory=d.factory)
                with self.assertRaises(Pending):
                    execute(root, factory=d.factory)
                self.assertEqual(d.attempts, 1)

    def test_omitted_counts_below_threshold(self):
        rows, r = self.replay({("A", "score", 1): "short"})
        self.assertEqual(rows[0]["attempts"][0]["calls"][0]["cache_write_tokens"], 0)
        self.assertEqual(r["usage"]["uncached_tokens"], 24 * 400 + 302)

    def test_no_hit_credit_on_reservation_including_write_premium(self):
        d = ProviderDouble()
        with self.assertRaises(LimitError):
            execute(self.root, factory=d.factory, stage_limit="0.000224")
        self.assertEqual(d.attempts, 0)
        self.assertEqual(reserve_price(2000, 48), Decimal("0.000274"))
        self.assertEqual(reserve_price(1023, 8), Decimal("0.0001063"))
        self.assertEqual(reserve_price(1024, 8), Decimal("0.000132"))

    def test_billing_buckets_long_threshold_and_bad_counts(self):
        u = Usage()
        u.add(272000, 1, cached_tokens=220000, cache_write_tokens=40000)
        u.add(272001, 3, cached_tokens=220000, cache_write_tokens=40000)
        expected = (
            100 * (12000 + 2 * 12001) + 10 * 660000 + 125 * 120000 + 500 + 750 * 3
        )
        self.assertEqual(u.cost, Decimal(expected) / 10**9)
        for a, b in [(True, 0), (1, -1), (9, 2), (0, 1.0)]:
            with self.assertRaises(ValueError):
                u.add(10, 2, cached_tokens=a, cache_write_tokens=b)

    def test_preserve_receipts_across_a_sweep_amendment(self):
        src = self.root / "checkout"
        src.mkdir()
        for name in set(sponsor.FIXED).union(*sponsor.REPORTS.values()):
            shutil.copyfile(sponsor.ROOT / name, src / name)
        root = self.root / "campaign"

        def lock(stage, alpha, plan=None):
            return digest(
                protocol_lock(
                    stage, alpha, "test-double", "test-parser", sweep_plan=plan
                )
            )

        with patch.object(sponsor, "ROOT", src):
            a = execute(root, spent="1.25", limit="1.29845")
            b = execute(
                root,
                "pilot",
                spent="1.25",
                limit="1.29845",
                approved_smoke=a["log_sha256"],
            )
            options = dict(
                approved_smoke=a["log_sha256"],
                approved_pilot=b["log_sha256"],
                spent="1.25",
                limit="1.29845",
            )
            plan = SweepPlan(20, "d" * 64, a["log_sha256"], b["log_sha256"])
            bank = make_bank("test-only")
            original = lock("sweep", bank, plan)
            doc = src / "ANALYSIS.md"
            doc.write_bytes(doc.read_bytes() + b"\nAmendment\n")
            self.assertNotEqual(original, lock("sweep", bank, plan))
            self.assertEqual(a["lock"], lock("smoke", DEMO))
            self.assertEqual(b["lock"], lock("pilot", PRACTICE))
            # A modified task is rejected even with newly computed stage hashes.
            gate = src / "gate.py"
            old = gate.read_bytes()
            gate.write_bytes(old + b"\n")
            with self.assertRaisesRegex(ValueError, "campaign"):
                execute(root, "sweep", sweep_plan=plan, stage_limit=0, **options)
            gate.write_bytes(old)
            # Only $0.00015 remains. Ignoring earlier stages would allow dispatch.
            d = ProviderDouble()
            with self.assertRaises(LimitError):
                execute(
                    root,
                    "sweep",
                    sweep_plan=plan,
                    factory=d.factory,
                    **options,
                )
            self.assertEqual(d.attempts, 0)
            self.assertEqual(
                Decimal(b["campaign_usd"]), Decimal("1.25") + Decimal("0.000012") * 4025
            )
            with closing(sqlite3.connect(root / "journal.sqlite")) as db:
                self.assertEqual(
                    db.execute("SELECT count(*) FROM events").fetchone()[0], 4025
                )
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM stages WHERE sealed IS NOT NULL"
                    ).fetchone()[0],
                    2,
                )

    def test_sealed_evidence_cannot_be_substituted(self):
        for name in ("operator.json", "manifest.json", "steps.jsonl"):
            root = self.root / name
            a = execute(root)
            f = root / "smoke" / "complete" / name
            f.write_bytes(f.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "unverified"):
                execute(root, "pilot", approved_smoke=a["log_sha256"])
