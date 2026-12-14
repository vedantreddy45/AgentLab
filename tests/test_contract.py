import json
import unittest
from pathlib import Path

from agentlab_refunds.contract import read_case
from agentlab_refunds.scenarios import SCENARIOS
from agentlab_refunds.simulator import POLICIES, bundle, canonical, digest

ROOT = Path(__file__).resolve().parents[1] / "fixtures"


class WireTests(unittest.TestCase):
    def test_shared_vectors(self):
        for path, value in json.loads((ROOT / "invalid.json").read_text()):
            with self.subTest(path=path):
                case = json.loads((ROOT / "golden.json").read_bytes())
                del case["integrity"]
                node = case
                *parents, key = path.split(".")
                for part in parents:
                    node = node[int(part) if part.isdigit() else part]
                if value == "REMOVE":
                    del node[key]
                else:
                    node[key] = value
                case["integrity"] = digest(case)
                with self.assertRaises(ValueError):
                    read_case(canonical(case))

    def test_catalog_roundtrip(self):
        for scenario in SCENARIOS.values():
            for name in POLICIES:
                case = bundle(name, scenario)
                self.assertEqual(read_case(canonical(case)), case)

    def test_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("install requirements-dev.txt for JSON Schema checks")
        schema = json.loads((ROOT / "case-v1.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for scenario in SCENARIOS.values():
            for name in POLICIES:
                validator.validate(bundle(name, scenario))
