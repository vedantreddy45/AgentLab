"""Replay published model decisions and exercise local inference without a model."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from agentlab_refunds.contract import read_case
from agentlab_refunds.local_eval import GUIDANCE, PROMPT, LocalPolicy, evaluate_local
from agentlab_refunds.report import summarize
from agentlab_refunds.scenarios import CONTROLS, EDGES, LIMITS, MATRIX, SCENARIOS
from agentlab_refunds.simulator import digest


def result(content, reason="stop"):
    return {
        "choices": [{"message": {"content": content}, "finish_reason": reason}],
        "usage": {"total_tokens": 20},
    }


class LocalTests(unittest.TestCase):
    def test_only_identical_greedy_histories_are_cached(self):
        action = '{"tool":"lookup","order":"O1"}'
        request = Mock(return_value=result(action))
        model = LocalPolicy("fake", request)
        history = [{"role": "user", "content": "request"}]
        model.action(history)["order"] = "untrusted"
        self.assertEqual(model.action(history)["order"], "O1")
        history.append({"role": "user", "content": "different balance"})
        model.action(history)
        self.assertEqual((model.calls, model.hits, model.tokens), (2, 1, 40))
        model.temperature = 0.3
        model.action(history)
        model.action(history)
        self.assertEqual((model.calls, model.hits), (4, 1))

    def test_invalid_model_outputs(self):
        for data in [
            result('{"tool":"finish","status":"success"}', "length"),
            result('{"tool":"lookup","order":"O1","order":"O2"}'),
            result('{"tool":"finish","status":"success","receipt":"P1"}'),
            result('{"tool":"refund","amount":true,"order":"O1","key":"K"}'),
            result('{"tool":"unknown"}'),
        ]:
            policy = LocalPolicy("fake", Mock(return_value=data))
            with self.assertRaises(ValueError):
                policy.action([])
            self.assertFalse(policy.cache)

    def test_provider_failure_does_not_disappear(self):
        adapter = LocalPolicy("fake", Mock(side_effect=TimeoutError))
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path) / "trial"
            stats = evaluate_local(adapter, [EDGES[0], LIMITS[0]], folder)
            self.assertEqual(stats["inconclusive"], 1)
            self.assertEqual(stats["scheduled"], 1)
            self.assertEqual(len(stats["errors"]), 2)
            with self.assertRaises(FileExistsError):
                evaluate_local(adapter, EDGES, folder)

    def test_public_evidence_matches_report(self):
        root = Path(__file__).resolve().parents[1] / "fixtures/live"
        summaries = json.loads((root / "summary.json").read_bytes())
        expected = {"qwen-base", "qwen-guided"} | {
            f"sample-{case}-{seed}"
            for case in ("half", "overhalf", "remaining")
            for seed in (43, 44, 45)
        }
        self.assertEqual(set(summaries), expected)
        for name, summary in summaries.items():
            with self.subTest(run=name):
                cases = [
                    read_case(raw) for raw in (root / (name + ".jsonl")).read_bytes().splitlines()
                ]
                ids = [c["case_id"] for c in cases]
                self.assertTrue(all(c["revisions"]["policy"] == "chat-1" for c in cases))
                if name.startswith("sample"):
                    self.assertEqual(ids, [name.split("-")[1]])
                    self.assertEqual(summary["cached"], 0)
                    self.assertEqual(summary["seed"], int(name.split("-")[2]))
                else:
                    self.assertCountEqual(
                        ids, [s.id for s in (*EDGES, *MATRIX, *CONTROLS, *LIMITS)]
                    )
                self.assertEqual(
                    summary["prompt_sha256"],
                    digest(PROMPT if name == "qwen-base" else PROMPT + GUIDANCE),
                )
                self.assertFalse(summary["errors"])
                positive = [c for c in cases if SCENARIOS[c["case_id"]].inject]
                for k, v in summarize(positive, []).items():
                    self.assertEqual(summary[k], v)
                controls = {
                    c["case_id"]: all(w["verdict"]["passed"] for w in c["worlds"].values())
                    for c in cases
                    if not SCENARIOS[c["case_id"]].inject
                }
                self.assertEqual(summary["controls"], controls)
                # All recorded trials finished within the tool budget.
                calls = sum(len(w["events"]) + 1 for c in cases for w in c["worlds"].values())
                self.assertEqual(calls, summary["requests"] + summary["cached"])
