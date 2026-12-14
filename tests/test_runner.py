import unittest
from unittest.mock import patch

from agentlab_refunds.contract import read_case, read_recording
from agentlab_refunds.runner import replay
from agentlab_refunds.scenarios import MATRIX
from agentlab_refunds.simulator import POLICIES, bundle, canonical, digest


class RunnerTests(unittest.TestCase):
    def test_only_operator_selects_policy(self):
        raw = canonical(bundle("fresh"))
        with patch.dict(POLICIES, {"fresh": self.fail}):
            self.assertEqual(read_recording(raw)["case_id"], "golden")
            self.assertEqual(replay(raw, policy="stable"), bundle("stable"))
        for name in ("chat", "unknown", "fresh-1"):
            with self.assertRaises(ValueError):
                replay(raw, policy=name)

    def test_revision_claim_is_separate_from_evidence(self):
        case = bundle("fresh")
        case["revisions"]["policy"] = "stable-1"
        del case["integrity"]
        case["integrity"] = digest(case)
        raw = canonical(case)
        self.assertEqual(read_recording(raw), case)
        with self.assertRaisesRegex(ValueError, "scripted policy"):
            read_case(raw)

    def test_reduce_all_layouts_and_preserve_faults(self):
        for s in MATRIX:
            case = bundle("fresh", s)
            remove = [row["id"] for row in case["initial"]["orders"][1:]]
            remove.extend(row["receipt"] for row in case["initial"]["ledger"])
            reduced = replay(canonical(case), policy="fresh", remove=remove)
            self.assertEqual(read_case(canonical(reduced)), reduced)
            self.assertEqual(
                reduced["initial"]["orders"], [{"id": "O1", "customer": "C1", "balance": 100000}]
            )
            self.assertEqual(reduced["initial"]["ledger"], [])
            self.assertEqual(case["initial"]["status_mode"], reduced["initial"]["status_mode"])
            for field in ("task", "oracle", "seed"):
                self.assertEqual(reduced[field], case[field])
            for w in "AB":
                for key in ("fault", "verdict"):
                    self.assertEqual(case["worlds"][w][key], reduced["worlds"][w][key])

    def test_no_implicit_input_changes(self):
        raw = canonical(bundle("fresh"))
        for row in ("O1", "O2", "P1", "R1", "bogus"):
            with self.assertRaises(ValueError):
                replay(raw, policy="fresh", remove=[row])

    def test_cli_outcomes_and_protected_rows(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from pathlib import Path

        from agentlab_refunds.__main__ import main

        golden = Path(__file__).parents[1] / "fixtures/golden.json"
        for name, code in [("fresh", 1), ("stable", 0), ("stop", 1)]:
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["--replay", str(golden), "--policy", name]), code)
            self.assertEqual(read_case(output.getvalue().encode()), bundle(name))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(
                main(["--replay", str(golden), "--policy", "stable", "--remove", "P1"]), 2
            )
            with self.assertRaises(SystemExit):
                main(["--replay", str(golden)])
