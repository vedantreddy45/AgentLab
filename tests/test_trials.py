"""Exercise paid-run accounting with offline responses only."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from agentlab_refunds.__main__ import main
from agentlab_refunds.chat import Chat, trials
from agentlab_refunds.contract import read_case
from agentlab_refunds.scenarios import GOLDEN
from tests.test_end_to_end import response


class TrialTests(unittest.TestCase):
    def test_variation_and_paid_calls(self):
        replies = []
        for key in ("K1", "K2"):
            for _ in "AB":
                for k in ("K1", key):
                    replies.append(response("refund", {"key": k, "amount": 25000, "order": "O1"}))
                replies.append(response("finish", {"status": "success"}))
        for r in replies:
            r["usage"]["cost_microusd"] = 3
        adapter = Chat("sim", lambda _: replies.pop(0), 120, 10)
        out, log = io.StringIO(), io.StringIO()
        with (
            patch("agentlab_refunds.chat.configured", return_value=adapter),
            redirect_stdout(out),
            redirect_stderr(log),
        ):
            self.assertEqual(main(["--chat", "--trials", "2"]), 1)
        stats = json.loads(log.getvalue())
        self.assertEqual(stats["outcomes_A_B"], {"pass/pass": 1, "fail/pass": 1})
        self.assertEqual(stats["distinct_recordings"], 2)
        self.assertEqual(stats["reported_microusd"], 36)
        self.assertEqual(stats["reserved_microusd"], 120)
        self.assertEqual(stats["revisions"], ["fake-1"])
        self.assertEqual(len([read_case(line.encode()) for line in out.getvalue().splitlines()]), 2)

    def test_partial_pairs_do_not_reset_budget(self):
        adapter = Chat("sim", lambda _: response("finish", {"status": "uncertain"}), 30, 10)
        cases, stats, code = trials(adapter, GOLDEN, 3)
        self.assertEqual((len(cases), stats["requests"], code), (1, 3, 2))
        self.assertEqual(stats["inconclusive_pairs"], 2)
        self.assertIsNone(stats["reported_microusd"])

    def test_over_ceiling_stops_before_next_call(self):
        reply = response("finish", {"status": "uncertain"})
        reply["usage"]["cost_microusd"] = 12
        _, stats, code = trials(Chat("sim", lambda _: reply, 100, 10), GOLDEN, 3)
        self.assertEqual((stats["requests"], stats["reported_microusd"], code), (1, 12, 2))

    def test_bounds_checked_before_network(self):
        with patch("agentlab_refunds.chat.configured") as make, redirect_stderr(io.StringIO()):
            for args in (
                ["--trials", "2"],
                ["--chat", "--trials", "0"],
                ["--chat", "--trials", "101"],
            ):
                with self.assertRaises(SystemExit):
                    main(args)
            make.assert_not_called()
