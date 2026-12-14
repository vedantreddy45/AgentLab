"""Check the public install contract without contacting a registry."""

import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


class DistributionTests(unittest.TestCase):
    def test_namespace_is_exclusive(self):
        project = CONFIG["project"]
        self.assertEqual(project["name"], "agentlab-refunds")
        self.assertEqual(project["scripts"], {"agentlab-refunds": "agentlab_refunds.__main__:main"})
        self.assertEqual(CONFIG["tool"]["setuptools"]["packages"], ["agentlab_refunds"])
        self.assertFalse((ROOT / "agentlab/__init__.py").exists())

    def test_license_matches_metadata(self):
        self.assertEqual(CONFIG["project"]["license"], "MIT")
        self.assertEqual(CONFIG["project"]["license-files"], ["LICENSE"])
        self.assertIn(
            "Copyright (c) 2026 Vedant Jatal", (ROOT / "LICENSE").read_text(encoding="utf-8")
        )
