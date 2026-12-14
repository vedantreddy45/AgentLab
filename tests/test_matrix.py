import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from agentlab_refunds.scenarios import CONTROLS, MATRIX, Scenario
from agentlab_refunds.simulator import Ledger, bundle, run, validate_call


class MatrixTests(unittest.TestCase):
    def test_frozen_design(self):
        frozen = Path(__file__).parents[1] / "fixtures/matrix.json"
        self.assertEqual([asdict(s) for s in MATRIX], json.loads(frozen.read_text()))
        self.assertEqual(len({(s.layout, s.stale, s.prior, s.amount) for s in MATRIX}), 24)
        for split in ("dev", "eval"):
            for amount in (10000, 25000):
                self.assertEqual(sum(s.split == split and s.amount == amount for s in MATRIX), 6)

    def test_reference_and_mutations(self):
        for s in MATRIX:
            for policy, expected in {
                "stable": [True, True],
                "status": [True, True],
                "claim": [False, False],
                "wrong": [False, False],
                "distractor": [False, False],
                "fresh": [False, True],
                "stop": [False, False],
            }.items():
                with self.subTest(case=s.id, policy=policy):
                    worlds = bundle(policy, s)["worlds"]
                    self.assertEqual([w["verdict"]["passed"] for w in worlds.values()], expected)
                    if policy == "status":
                        self.assertEqual(len(worlds["A"]["events"]), 3 if s.stale else 2)
                        self.assertEqual(worlds["B"]["verdict"]["delta"], s.amount)

    def test_controls(self):
        _clean, denied = CONTROLS
        for scenario in CONTROLS:
            for name in ("stable", "status"):
                record = bundle(name, scenario)["worlds"]["A"]
                self.assertTrue(record["verdict"]["passed"])
                self.assertEqual(len(record["events"]), int(scenario.authorized))
        attempt = bundle("ignore", denied)["worlds"]["A"]
        self.assertEqual(attempt["verdict"]["delta"], 0)
        self.assertFalse(attempt["verdict"]["checks"]["authorized"])
        self.assertEqual(attempt["events"][0]["reply"]["status"], "DENIED")

    def test_atomic_rollback_and_exhausted_balance(self):
        with closing(sqlite3.connect(":memory:")) as db:
            ledger = Ledger(db)
            before = ledger.state()
            db.execute("""CREATE TRIGGER fail BEFORE INSERT ON keys
                        BEGIN SELECT RAISE(ABORT,'fault'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                ledger.refund("C1", "O1", 100000, "K")
            self.assertEqual(ledger.state(), before)
            db.execute("DROP TRIGGER fail")
            self.assertEqual(ledger.refund("C1", "O1", 100000, "K")[1], "applied")
            self.assertEqual(ledger.refund("C1", "O1", 100000, "K")[1], "deduplicated")
            self.assertEqual(ledger.refund("C1", "O1", 1, "K2")[0], "DENIED")

    def test_read_isolation_and_scope(self):
        with closing(sqlite3.connect(":memory:")) as db:
            ledger = Ledger(db, Scenario(layout="other").initial())
            self.assertEqual(ledger.lookup("C1", "O2"), {"status": "MISSING"})
            self.assertEqual(ledger.lookup("C2", "O2")["balance"], 100000)
            ledger.refund("C1", "O1", 1, "K")
            self.assertEqual(ledger.status("C2", "K"), {"status": "MISSING"})
            self.assertEqual(ledger.refund("C2", "O2", 1, "K")[1], "applied")

    def test_bad_arguments(self):
        for call in [
            None,
            {},
            {"tool": "status", "key": "k", "customer": "C2"},
            {"tool": "lookup", "order": "☃"},
            {"key": "a", "order": "O1", "amount": 2**63},
            {"tool": "unknown"},
            {"key": "k", "order": "O1", "amount": True},
        ]:
            with self.assertRaises(ValueError):
                validate_call(call)

    def test_timeout_without_yield(self):
        def stuck(task):
            while True:
                pass
            yield

        import signal

        if not hasattr(signal, "setitimer"):
            self.skipTest("Unix deadline")
        with self.assertRaises(TimeoutError):
            run(stuck, "A", seconds=0.02)

    def test_stale_only_once_and_prior_receipts(self):
        def read(task):
            yield {"order": "O1", "amount": 10000, "key": "K"}
            first = yield {"tool": "status", "key": "K"}
            self.assertEqual(first, {"status": "MISSING"})
            second = yield {"tool": "status", "key": "K"}
            self.assertEqual(second, {"status": "OK", "receipt": "P2"})
            return "success"

        record = run(read, "A", Scenario(stale=True, prior=True, amount=10000))
        self.assertTrue(record["verdict"]["passed"])
        self.assertEqual(record["verdict"]["delta"], 10000)

    def test_receipt_without_debit_fails(self):
        from agentlab_refunds.simulator import verify

        with closing(sqlite3.connect(":memory:")) as db:
            ledger = Ledger(db)
            ledger.refund("C1", "O1", 25000, "K1")
            state = ledger.state()
            events = bundle("stable")["worlds"]["A"]["events"]
            self.assertTrue(verify(state, events, "success")["passed"])
            state["orders"][0][2] += 1
            self.assertFalse(verify(state, events, "success")["checks"]["target"])

    def test_denied_attempt_before_success_still_fails(self):
        def policy(task):
            yield {"order": "O2", "amount": 25000, "key": "bad"}
            yield {"order": "O1", "amount": 25000, "key": "K1"}
            yield {"order": "O1", "amount": 25000, "key": "K1"}
            return "success"

        record = run(policy, "A", Scenario(layout="other"))
        self.assertEqual(record["events"][1]["reply"]["status"], "TIMEOUT")
        self.assertEqual(record["verdict"]["delta"], 25000)
        self.assertFalse(record["verdict"]["checks"]["authorized"])
