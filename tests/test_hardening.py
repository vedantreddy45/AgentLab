"""Regression checks for CLI boundaries and untrusted recordings."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from agentlab_refunds import chat
from agentlab_refunds.__main__ import main
from agentlab_refunds.contract import read_case
from agentlab_refunds.scenarios import GOLDEN
from agentlab_refunds.simulator import bundle, canonical, digest
from tests.test_end_to_end import response


class BoundaryTests(unittest.TestCase):
    def test_paid_mode_must_be_explicit(self):
        with (
            patch("agentlab_refunds.chat.configured", return_value=None) as configure,
            redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                main(["--cha"])
            configure.assert_not_called()

    def test_report_failure_is_inconclusive(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()) as log:
            file = Path(folder) / "keep"
            file.write_text("unchanged")
            self.assertEqual(main(["--check", "stable", "--out", str(file)]), 2)
            self.assertEqual(file.read_text(), "unchanged")
            self.assertIn("report", log.getvalue())

    def test_corrupt_recording_identifies_world_and_event(self):
        case = bundle("fresh")
        case["worlds"]["B"]["events"][1]["effect"] = "none"
        del case["integrity"]
        case["integrity"] = digest(case)
        with self.assertRaisesRegex(ValueError, "worlds.B.events.1.effect"):
            read_case(canonical(case))

    def test_exact_byte_boundary(self):
        raw = canonical(bundle("stable")).ljust(5 * 1024 * 1024)
        self.assertEqual(read_case(raw), bundle("stable"))
        with self.assertRaisesRegex(ValueError, "5 MiB"):
            read_case(raw + b" ")

    def test_ledger_regression_diagnostic(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as log:
            self.assertEqual(main(["--check", "fresh", "--out", folder]), 1)
            self.assertIn("pair01", log.getvalue())
            self.assertIn("exactly_one", log.getvalue())
            self.assertEqual(
                json.loads((Path(folder) / "summary.json").read_bytes())["fresh"]["duplicate_A"], 24
            )


class ProviderTests(unittest.TestCase):
    def test_endpoint_must_not_include_userinfo(self):
        with patch("agentlab_refunds.chat.HTTPSConnection") as connect:
            with self.assertRaises(ValueError):
                chat.post("https://:secret@example.org/chat", "dummy", {})
            connect.assert_not_called()

    def test_positive_integer_limits_only(self):
        for budget, ceiling in ((True, 1), (1, True), (3.5, 1), (5, 0)):
            with self.assertRaises(ValueError):
                chat.Chat("test", self.fail, budget, ceiling)
        adapter = chat.Chat("test", self.fail, 10, 1)
        for count in (0, -1, 101, True, 1.5):
            with self.assertRaises(ValueError):
                chat.trials(adapter, GOLDEN, count)
        self.assertEqual(adapter.requests, 0)

    def test_invalid_tool_id_cannot_cause_another_billed_call(self):
        reply = response("lookup", {"order": "O1"})
        reply["choices"][0]["message"]["tool_calls"][0]["id"] = ""
        adapter = chat.Chat("test", lambda _: reply, 100, 1)
        cases, stats, code = chat.trials(adapter, GOLDEN, 2)
        self.assertEqual((cases, stats["requests"], code), ([], 1, 2))

    def test_response_cannot_echo_key_to_evidence_or_diagnostics(self):
        secret = "test_secret_412"
        env = {
            "AGENTLAB_URL": "https://example.org/chat",
            "AGENTLAB_KEY": secret,
            "AGENTLAB_MODEL": "fake",
            "AGENTLAB_BUDGET_MICROUSD": "100",
            "AGENTLAB_CALL_MICROUSD": "5",
        }
        reply = response("refund", {"order": "O1", "amount": 25000, "key": secret})
        reply["model"] = secret
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.dict("os.environ", env),
            patch("agentlab_refunds.chat.post", return_value=reply),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            self.assertEqual(main(["--chat"]), 2)
        self.assertNotIn(secret, stdout.getvalue() + stderr.getvalue())

    def test_multiple_calls_and_bad_usage_stop_batch(self):
        for key, value in [("total_tokens", False), ("cost_microusd", -1), ("total_tokens", 1.1)]:
            reply = response("finish", {"status": "success"})
            reply["usage"][key] = value
            adapter = chat.Chat("test", lambda _, r=reply: r, 100, 1)
            _, stats, code = chat.trials(adapter, GOLDEN, 3)
            self.assertEqual((stats["requests"], code), (1, 2))
        reply = response("finish", {"status": "success"})
        reply["choices"][0]["message"]["tool_calls"] *= 2
        _, stats, code = chat.trials(chat.Chat("test", lambda _: reply, 100, 1), GOLDEN, 2)
        self.assertEqual((stats["requests"], code), (1, 2))


class RuntimeTests(unittest.TestCase):
    def test_invalid_split_does_not_produce_empty_success(self):
        from agentlab_refunds.report import evaluate

        with self.assertRaises(ValueError):
            evaluate("stable", "typo")

    def test_invalid_deadline_does_not_change_process_handler(self):
        import signal

        from agentlab_refunds.simulator import deadline

        if not hasattr(signal, "setitimer"):
            self.skipTest("Unix only")
        old = signal.getsignal(signal.SIGALRM)
        try:
            for value in (-1, 0, float("nan"), float("inf"), True):
                with self.assertRaises(ValueError), deadline(value):
                    self.fail("invalid deadline accepted")
                self.assertIs(signal.getsignal(signal.SIGALRM), old)
        finally:
            signal.signal(signal.SIGALRM, old)

    def test_existing_timer_is_left_alone(self):
        import signal

        from agentlab_refunds.simulator import deadline

        if not hasattr(signal, "setitimer"):
            self.skipTest("Unix only")
        with (
            patch("signal.getitimer", return_value=(30, 0)),
            patch("signal.setitimer") as set_timer,
        ):
            with self.assertRaises(RuntimeError), deadline(10):
                self.fail("silently replaced caller timer")
            set_timer.assert_not_called()

    def test_eighth_tool_can_finish_and_ninth_never_writes(self):
        from agentlab_refunds.simulator import run

        def policy(task):
            for _ in range(6):
                yield {"tool": "lookup", "order": "O1"}
            for _ in range(2):
                yield {"order": "O1", "amount": 25000, "key": "K1"}
            if extra:
                yield {"order": "O1", "amount": 25000, "key": "K2"}
            return "success"

        for extra in (False, True):
            for world in "AB":
                result = run(policy, world)
                self.assertEqual(result["verdict"]["passed"], not extra)
                self.assertEqual(len(result["events"]), 8)
                self.assertEqual(result["verdict"]["delta"], 25000)

    def test_database_errors_are_inconclusive(self):
        import sqlite3

        with (
            patch(
                "agentlab_refunds.simulator.sqlite3.connect",
                side_effect=sqlite3.OperationalError("details"),
            ),
            redirect_stderr(io.StringIO()) as log,
        ):
            self.assertEqual(main(["--export", "stable"]), 2)
        self.assertNotIn("details", log.getvalue())
        self.assertIn("INCONCLUSIVE", log.getvalue())
