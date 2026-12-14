"""Keep the public walkthrough executable in CI and from source archives."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GuideTests(unittest.TestCase):
    def test_local_links(self):
        pages = [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md"), ROOT / "examples/README.md"]
        for page in pages:
            for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
                if link.startswith("https://"):
                    continue
                path, _, anchor = link.partition("#")
                target = (page.parent / path).resolve() if path else page
                self.assertTrue(
                    target.is_relative_to(ROOT) and target.is_file(), f"{page.name} links to {link}"
                )
                if anchor:
                    headings = re.findall(
                        r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.MULTILINE
                    )
                    self.assertIn(
                        anchor, [h.lower().replace(".", "").replace(" ", "-") for h in headings]
                    )

    def test_examples(self):
        for name, lines in {
            "basic_agent": [
                "A TIMEOUT OK receipts ['P1', 'P2'] new paise 50000",
                "B TIMEOUT OK receipts ['P1'] new paise 25000",
            ],
            "safe_retry": ["A deduplicated P1 25000", "B applied P1 25000"],
            "custom_policy": ["52 worlds passed including both controls"],
        }.items():
            with self.subTest(example=name):
                result = subprocess.run(
                    [sys.executable, "-m", f"examples.{name}"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=True,
                )
                self.assertEqual(result.stdout.splitlines(), lines)
