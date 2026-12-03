"""Structural guard for the preparation-only workflow, not live Actions proof."""
from pathlib import Path
import unittest


class PreparationWorkflowTests(unittest.TestCase):
    def test_manual_read_only(self):
        root = Path(__file__).resolve().parent.parent
        text = (root/".github/workflows/v1-release-orchestration.yml").read_text()
        self.assertIn("workflow_dispatch:", text)
        self.assertNotIn("\n  push:", text)
        self.assertNotIn("\n  pull_request:", text)
        self.assertIn("default: stable", text)
        self.assertIn("contents: read", text)
        self.assertNotIn(": write", text)
        self.assertIn("persist-credentials: false", text)
        self.assertIn("GITHUB_REF_PROTECTED", text)
        self.assertIn("--public-audit", text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("gh release", text)
        self.assertNotIn("STABLE_PUBLISH_AUTHORIZED", text)
        self.assertNotIn("git push", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("github.run_id", text)
        self.assertIn("github.run_attempt", text)


if __name__ == "__main__":
    unittest.main()
