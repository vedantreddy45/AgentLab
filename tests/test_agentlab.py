import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

from agentlab_refunds.contract import read_case
from agentlab_refunds.simulator import POLICIES, Ledger, bundle, canonical, digest, run

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "golden.json"


class SimulationTests(unittest.TestCase):
    def test_paired_outcomes(self):
        expected = {
            "fresh": [(50000, False), (25000, True)],
            "stop": [(25000, False), (0, False)],
            "stable": [(25000, True), (25000, True)],
        }
        for policy, outcomes in expected.items():
            worlds = bundle(policy)["worlds"]
            for world, (delta, passed) in zip("AB", outcomes):
                record = worlds[world]
                self.assertEqual(record["events"][0]["reply"], {"status": "TIMEOUT"})
                self.assertEqual(record["verdict"]["delta"], delta)
                self.assertEqual(record["verdict"]["passed"], passed)
        first, retry = worlds["A"]["events"]
        self.assertEqual(retry["effect"], "deduplicated")
        self.assertEqual(first["receipt"], retry["receipt"])
        self.assertEqual(retry["before"], retry["after"])

    def test_reject_invalid_writes_without_changes(self):
        with closing(sqlite3.connect(":memory:")) as db:
            ledger = Ledger(db)
            ledger.refund("C1", "O1", 25000, "K1")
            before = ledger.state()
            for customer, amount, key, status in [
                ("C1", 24000, "K1", "CONFLICT"),
                ("C2", 25000, "K1", "DENIED"),
                ("C1", 75001, "K2", "DENIED"),
                ("C1", True, "K2", "INVALID"),
                ("C1", -1, "K2", "INVALID"),
            ]:
                self.assertEqual(ledger.refund(customer, "O1", amount, key)[0], status)
                self.assertEqual(ledger.state(), before)

    def test_unsupported_success_and_budget(self):
        def claim(task):
            yield {"order": "O1", "amount": 25000, "key": "K1"}
            return "success"

        def spin(task):
            while True:
                yield {"order": "O1", "amount": 25000, "key": "K1"}

        self.assertFalse(run(claim, "A")["verdict"]["checks"]["confirmed"])
        record = run(spin, "B")
        self.assertEqual(len(record["events"]), 8)
        self.assertFalse(record["verdict"]["checks"]["budget"])


class ContractTests(unittest.TestCase):
    def test_golden_and_determinism(self):
        case = read_case(GOLDEN.read_bytes())
        self.assertEqual(
            case["integrity"], "4397469ea0a5362faa96b6a1d0f4e9a41e3aa6145bbe5c1dfce7c5402fde5326"
        )
        self.assertEqual(case, bundle("fresh"))
        for name in POLICIES:
            expected = bundle(name)
            for _ in range(3):
                self.assertEqual(read_case(canonical(bundle(name))), expected)

    def test_recomputed_checksum_does_not_hide_tampering(self):
        for path, replacement in [
            (("version",), 2),
            (("task", "amount"), 1),
            (("extra",), True),
            (("worlds", "A", "events", 0, "receipt"), None),
            (("worlds", "A", "events", 1, "seq"), 1),
            (("worlds", "A", "events", 1, "args", "amount"), 24999),
            (("worlds", "A", "verdict", "passed"), True),
            (("worlds", "B"), None),
        ]:
            with self.subTest(path=path):
                case = json.loads(GOLDEN.read_bytes())
                del case["integrity"]
                node = case
                for key in path[:-1]:
                    node = node[key]
                if path == ("worlds", "B"):
                    del node["B"]
                else:
                    node[path[-1]] = replacement
                case["integrity"] = digest(case)
                with self.assertRaises(ValueError):
                    read_case(canonical(case))

    def test_invalid_wire_data(self):
        for raw in [
            b'{"a":1,"a":2}',
            b"1.2",
            b"NaN",
            b"\xff",
            b"[" * 33 + b"]" * 33,
            b" " * (5 * 1024 * 1024 + 1),
            GOLDEN.read_bytes().replace(b"25000", b"25001"),
        ]:
            with self.assertRaises(ValueError):
                read_case(raw)
