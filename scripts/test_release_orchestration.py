"""Structural guard for preparation-only workflow, not live Actions proof."""
from pathlib import Path
import unittest


class PreparationWorkflowTests(unittest.TestCase):
    def test_manual_default_and_boundary(self):
        root = Path(__file__).resolve().parent.parent
        text = (root/".github/workflows/v1-release-orchestration.yml").read_text()
        capture, prepare = text.split("\n  prepare:\n", 1)
        self.assertIn("workflow_dispatch:", text)
        self.assertNotIn("\n  push:", text)
        self.assertNotIn("\n  pull_request:", text)
        self.assertIn("default: stable", text)
        self.assertIn("contents: read", capture)
        self.assertNotIn(": write", capture)
        self.assertNotIn("secrets.", capture)
        self.assertIn("persist-credentials: false", text)
        self.assertIn("GITHUB_REF_PROTECTED", capture)
        self.assertIn("release_prepare.py capture", capture)
        self.assertIn("BOXWEAVE_RELEASE_PREPARATION_ENABLED == 'true'", prepare)
        self.assertIn("environment: boxweave-release-preparation", prepare)
        self.assertIn("permission-contents: write", prepare)
        self.assertIn("permission-pull-requests: write", prepare)
        self.assertIn("permission-checks: read", prepare)
        self.assertNotIn("permission-administration", prepare)
        self.assertNotIn("permission-checks: write", prepare)
        self.assertNotIn("actions/setup-go", prepare)
        self.assertIn("release_prepare.py prepare", prepare)
        self.assertNotIn("gh release", text)
        self.assertNotIn("STABLE_PUBLISH_AUTHORIZED", text)
        self.assertNotIn("git push", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("GITHUB_RUN_ID", text)
        self.assertIn("GITHUB_RUN_ATTEMPT", text)
        self.assertIn("needs.capture.outputs.bundle_name", prepare)
        self.assertIn("inputs.review_json", capture)


if __name__ == "__main__":
    unittest.main()
