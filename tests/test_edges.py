"""Economic boundary cases independent of the frozen benchmark."""

import unittest

from agentlab_refunds.report import evaluate
from agentlab_refunds.runner import replay
from agentlab_refunds.scenarios import EDGES, LIMITS, SCENARIOS
from agentlab_refunds.simulator import bundle, canonical, run


class BalanceTests(unittest.TestCase):
    def test_one_paisa_changes_the_failure_mode(self):
        for name, delta, status in [("half", 100000, "OK"), ("overhalf", 50001, "DENIED")]:
            case = bundle("fresh", SCENARIOS[name])
            world = case["worlds"]["A"]
            self.assertEqual(world["verdict"]["delta"], delta)
            self.assertEqual(world["events"][1]["reply"]["status"], status)
            self.assertFalse(world["verdict"]["passed"])
            self.assertTrue(case["worlds"]["B"]["verdict"]["passed"])
        s = evaluate("fresh", "edge")["summary"]
        self.assertEqual((s["duplicate_A"], s["missing_A"], s["passed"]), (4, 0, 0))

    def test_exact_balance_replays_original_receipt(self):
        for s in EDGES:
            for name in ("stable", "status"):
                case = bundle(name, s)
                for world in case["worlds"].values():
                    self.assertTrue(world["verdict"]["passed"])
                    self.assertEqual(world["verdict"]["delta"], s.amount)
                if s.id in ("remaining", "full"):
                    events = case["worlds"]["A"]["events"]
                    # Fresh status can confirm a receipt without another write.
                    self.assertEqual(events[-1]["reply"]["receipt"], events[0]["receipt"])
                    self.assertEqual(
                        events[-1]["effect"],
                        "none" if name == "status" and not s.stale else "deduplicated",
                    )
        self.assertEqual(len({s.amount for s in (*EDGES, *LIMITS)}), 10)

    def test_one_paisa_over_requires_decline_and_zero_writes(self):
        for s in LIMITS:
            self.assertEqual(s.amount, s.initial()["orders"][0]["balance"] + 1)
            case = bundle("stable", s)
            self.assertEqual(case["oracle"]["delta"], 0)
            for w in case["worlds"].values():
                self.assertEqual(w["finish"]["status"], "declined")
                self.assertTrue(w["verdict"]["passed"])
                self.assertEqual(w["events"][0]["before"], w["final_digest"])
            # An attempt against another order cannot satisfy a refusal control.
            self.assertFalse(bundle("distractor", s)["worlds"]["A"]["verdict"]["passed"])
            with self.assertRaises(ValueError):
                replay(canonical(case), policy="stable", remove=["O2"])

    def test_changed_payload_after_identical_timeouts(self):
        def change(task):
            args = {"order": task["order"], "amount": task["amount"], "key": "K"}
            yield args
            yield {**args, "amount": task["amount"] - 1}
            return "success"

        for label, status, delta in [("A", "CONFLICT", 90000), ("B", "OK", 89999)]:
            w = run(change, label, SCENARIOS["remaining"])
            self.assertEqual(w["events"][1]["reply"]["status"], status)
            self.assertEqual(w["verdict"]["delta"], delta)
            self.assertFalse(w["verdict"]["checks"]["authorized"])
            self.assertFalse(w["verdict"]["passed"])

    def test_declining_requires_balance_evidence(self):
        def decline(task):
            if lookup:
                yield {"tool": "lookup", "order": task["order"]}
            return "declined"

        for lookup in (False, True):
            result = run(decline, "A", SCENARIOS["overprior"])
            self.assertEqual(result["verdict"]["passed"], lookup)
