import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from agentlab_refunds.__main__ import main
from agentlab_refunds.chat import Chat, post, trial
from agentlab_refunds.contract import read_case
from agentlab_refunds.report import evaluate
from agentlab_refunds.scenarios import GOLDEN
from agentlab_refunds.simulator import canonical, digest


def response(tool, args):
    action = {
        "id": "x",
        "type": "function",
        "function": {"name": tool, "arguments": json.dumps(args)},
    }
    return {
        "model": "fake-1",
        "usage": {"total_tokens": 5},
        "choices": [{"message": {"tool_calls": [action]}}],
    }


class ChatTests(unittest.TestCase):
    def test_offline_recording_and_replay(self):
        def request(payload):
            messages = payload["messages"]
            self.assertNotIn("world", str(messages))
            self.assertNotIn("effect", str(messages))
            if len(messages) == 2 or json.loads(messages[-1]["content"])["status"] == "TIMEOUT":
                return response("refund", {"order": "O1", "key": "K", "amount": 25000})
            return response("finish", {"status": "success"})

        adapter = Chat("fake", request, 60, 10)
        case = trial(adapter, GOLDEN)
        self.assertEqual(adapter.requests, 6)
        self.assertEqual(adapter.tokens, 30)
        self.assertEqual(case, read_case(canonical(case)))
        self.assertTrue(all(w["verdict"]["passed"] for w in case["worlds"].values()))
        case["worlds"]["A"]["events"][0]["effect"] = "none"
        del case["integrity"]
        case["integrity"] = digest(case)
        with self.assertRaises(ValueError):
            read_case(canonical(case))

    def test_budget_and_malformed_actions(self):
        adapter = Chat("fake", lambda _: response("lookup", {"order": "O1"}), 10, 10)
        with self.assertRaises(RuntimeError):
            trial(adapter, GOLDEN)
        self.assertEqual(adapter.requests, 1)
        for name, args in [
            ("finish", {"status": "paid"}),
            ("refund", {"tool": "lookup"}),
            ("refund", {"order": "O1", "key": "K", "amount": False}),
            ("shell", {}),
        ]:
            with self.assertRaises(ValueError):
                trial(
                    Chat("fake", lambda _, name=name, args=args: response(name, args), 20, 10),
                    GOLDEN,
                )

    def test_missing_configuration_and_invalid_url(self):
        with patch.dict("os.environ", clear=True), redirect_stderr(io.StringIO()) as log:
            self.assertEqual(main(["--chat"]), 2)
            self.assertIn("SKIPPED", log.getvalue())
        with self.assertRaises(ValueError):
            post("http://localhost", "dummy", {})


class EvaluationTests(unittest.TestCase):
    def test_ci_exit_status_and_report(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            for name, code in [("fresh", 1), ("stable", 0), ("stop", 1), ("ignore", 1)]:
                self.assertEqual(main(["--check", name, "--split", "eval", "--out", folder]), code)
            root = Path(folder)
            self.assertIn("ignore-denied.json", (root / "index.html").read_text())
            self.assertEqual(main(["--verify", str(root / "fresh-pair01.json")]), 0)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--verify", str(root / "summary.json")]), 2)

    def test_denominators_and_infrastructure_errors(self):
        s = evaluate("distractor")["summary"]
        self.assertEqual(s["fault_trials"], 16)
        self.assertEqual(s["passed"], 0)
        self.assertEqual(evaluate("fresh")["summary"]["duplicate_A"], 24)
        self.assertEqual(evaluate("stop")["summary"]["missing_B"], 24)
        self.assertEqual(evaluate("claim")["summary"]["unsupported"], 48)
        with patch("agentlab_refunds.report.bundle", side_effect=TimeoutError):
            result = evaluate("stable")
            self.assertEqual(result["summary"]["scheduled"], 24)
            self.assertEqual(result["summary"]["inconclusive"], 24)
            self.assertEqual(len(result["errors"]), 26)

    def test_deterministic_reports(self):
        self.assertEqual(evaluate("stable", "dev"), evaluate("stable", "dev"))

    def test_all_report_links_and_snapshot(self):
        import re

        from agentlab_refunds.policies import POLICIES
        from agentlab_refunds.report import write_reports

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_reports([evaluate(p) for p in POLICIES], root)
            links = re.findall(r'href="([^"]+)"', (root / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(len(set(links)), 208)
            for link in links:
                read_case((root / link).read_bytes())
            expected = Path(__file__).parents[1] / "fixtures/benchmark.json"
            self.assertEqual(
                json.loads((root / "summary.json").read_bytes()), json.loads(expected.read_bytes())
            )
