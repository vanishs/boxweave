"""Optional checkpoint identity and continuation regressions."""
import argparse
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import checkpoint, tasks
from harness.common import HarnessError


class ResumeSkillTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "--allow-empty", "-qm", "base")
        self.cp = Path(self.temp.name) / "checkpoint.json"
        checkpoint.run(argparse.Namespace(action="capture", file=self.cp,
                       kind="local", work_ref="fixture/current", attempt_ref="producer",
                       objective="verify", stage="test", repository="fixture/repo",
                       next_safe_action="read original", operation_id=["original"]), self.root)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True)

    def check(self, **kwargs):
        return checkpoint.run(argparse.Namespace(action="check", file=self.cp, **kwargs), self.root)

    def test_wrong_independently_expected_task_ref_refuses(self):
        with self.assertRaisesRegex(HarnessError, "work_ref"):
            self.check(expect_work_ref="fixture/old")

    def test_wrong_independently_expected_repository_refuses(self):
        with self.assertRaisesRegex(HarnessError, "repository"):
            self.check(expect_repository="fixture/other")

    def test_correct_scope_does_not_certify_original_output(self):
        result, code = self.check(expect_work_ref="fixture/current",
                                  expect_repository="fixture/repo")
        self.assertEqual(code, 1)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["pending_output"], ["original"])
        self.assertEqual(self.check()[0], result)

    def test_dirty_retained_work_is_not_rewritten(self):
        p = self.root / "draft.txt"
        p.write_text("uncommitted\n")
        self.git("add", "draft.txt")
        p.write_text("unstaged\n")
        before = self.git("status", "--porcelain")
        result, code = self.check(expect_work_ref="fixture/current")
        self.assertEqual(code, 1)
        self.assertIn("dirty or unknown worktree requires independent review", result["issues"])
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual(p.read_text(), "unstaged\n")

    def test_pending_output_is_conservative_when_duplicate_claims_conflict(self):
        data = checkpoint.read_checkpoint(self.cp)
        data["original_operations"].append({"operation_id": "original",
                                            "output_review": "CONSUMED"})
        self.assertEqual(checkpoint.pending_output(data), ["original"])

    def test_independent_ready_work_does_not_clear_blocked_dependency(self):
        data = {"work_ref": "fixture/current", "objective": "verify", "tasks": [
            {"id": "original", "acceptance": "original observed", "state": "BLOCKED",
             "note": "pending output", "depends_on": []},
            {"id": "dependent", "acceptance": "verified effect", "state": "PENDING",
             "depends_on": ["original"]},
            {"id": "independent", "acceptance": "review source", "state": "PENDING",
             "depends_on": []}]}
        result = tasks.continuation(data)
        self.assertEqual(result["decision"], "CONTINUE")
        self.assertEqual([x["id"] for x in result["actionable"]], ["independent"])
        self.assertEqual(result["waiting"], [{"id": "dependent", "on": ["original"]}])
        self.assertEqual(result["blocked"][0]["id"], "original")

    def test_cli_checks_expected_identity_before_action(self):
        p = subprocess.run([sys.executable, str(ROOT / "dev/bwdev"), "--json",
                            "checkpoint", "check", str(self.cp),
                            "--expect-work-ref", "fixture/old"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2, p.stderr)
        result = json.loads(p.stdout)
        self.assertIn("work_ref", result["error"])
        self.assertNotIn("next_safe_action", result)


if __name__ == "__main__":
    unittest.main()
