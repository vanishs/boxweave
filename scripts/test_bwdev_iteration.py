"""Optional local iteration hints must not narrow the actual PR gate."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import verification
from harness.common import HarnessError


class IterationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("commit", "--allow-empty", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.put("dev/doc_audit.py", "original")
        self.git("add", ".")
        self.git("commit", "-qm", "helper change")
        self.start = self.git("rev-parse", "HEAD")
        self.put("docs/note.md", "follow-up")
        self.git("add", ".")
        self.git("commit", "-qm", "follow-up")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()

    def put(self, path, value):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)

    def test_iteration_preserves_full_plan(self):
        before = verification.plan(self.root)
        result = verification.plan(self.root, self.start)
        focus = result.pop("local_iteration")
        self.assertEqual(result, before)
        self.assertIn("doc-audit-fixture", result["recommended_local_checks"])
        self.assertEqual(focus["changed_paths"], ["docs/note.md"])
        self.assertNotIn("doc-audit-fixture", focus["recommended_local_checks"])
        self.assertEqual(focus["since"], self.start)

    def test_iteration_includes_all_dirty_layers(self):
        self.put("dev/doc_audit.py", "staged")
        self.git("add", "dev/doc_audit.py")
        self.put("dev/doc_audit.py", "original")
        self.put("docs/note.md", "unstaged")
        self.put("scripts/test_bwdev_new.py", "untracked")
        result = verification.plan(self.root, self.start)["local_iteration"]
        self.assertEqual(result["changed_paths"],
                         ["dev/doc_audit.py", "docs/note.md", "scripts/test_bwdev_new.py"])
        self.assertIn("doc-audit-fixture", result["recommended_local_checks"])

    def test_invalid_start_and_missing_base_refused(self):
        for value in ("HEAD", "f" * 40):
            with self.assertRaises(HarnessError):
                verification.plan(self.root, value)
        self.git("update-ref", "-d", "refs/remotes/origin/v1")
        with self.assertRaisesRegex(HarnessError, "full PR scope"):
            verification.plan(self.root, self.start)
        self.assertIsNone(verification.plan(self.root)["changed_paths"])

    def test_unrelated_commit_refused(self):
        tree = self.git("rev-parse", "HEAD^{tree}")
        foreign = self.git("commit-tree", tree, "-m", "unrelated")
        with self.assertRaisesRegex(HarnessError, "between"):
            verification.plan(self.root, foreign)

    def test_empty_iteration_does_not_remove_full_checks(self):
        result = verification.plan(self.root, self.git("rev-parse", "HEAD"))
        self.assertEqual(result["local_iteration"]["changed_paths"], [])
        self.assertIn("doc-audit-fixture", result["recommended_local_checks"])


if __name__ == "__main__":
    unittest.main()
