"""Focused CI fixture routing and whole-PR whitespace guidance."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import verification


class CiSkillTests(unittest.TestCase):
    def plan(self, paths):
        with patch.object(verification, "changed_paths", return_value=("a" * 40, paths)):
            return verification.plan(ROOT)

    def test_document_name_is_not_native_recovery_change(self):
        result = self.plan([".agents/skills/verification/references/ci-recovery.md"])
        self.assertIn("bwdev", result["recommended_local_checks"])
        self.assertNotIn("recovery-fixture", result["recommended_local_checks"])
        self.assertFalse(any(x.startswith("ci-") for x in result["recommended_local_checks"]))
        self.assertEqual(result["status"], "PLAN_ONLY")

    def test_ci_helpers_select_existing_fixtures(self):
        for path, expected in (
            ("scripts/ci_run_report.py", {"ci-report-fixture"}),
            ("scripts/ci_read_metrics.py", {"ci-report-fixture", "ci-metrics-fixture"}),
            ("scripts/ci_source_evidence.py", {"ci-source-fixture"}),
            ("scripts/ci_source_checks.py", {"ci-source-fixture", "ci-source-checks-fixture"}),
            ("scripts/test_ci_source_checks.py", {"ci-source-checks-fixture"}),
            ("scripts/ci_candidate_build.py", {"ci-candidate-build-fixture"}),
            ("scripts/ci_native_modes.json", {"ci-native-build-fixture", "ci-native-development-fixture"}),
            ("scripts/ci_native_perf.py", {"ci-report-fixture", "ci-native-perf-fixture"}),
            ("scripts/pr191_s2_witness_map.json", {"ci-s2-gate-fixture", "ci-s2-witness-fixture"}),
        ):
            with self.subTest(path=path):
                result = self.plan([path])
                self.assertEqual({x for x in result["recommended_local_checks"] if x.startswith("ci-")}, expected)

    def test_unknown_scope_stays_conservative(self):
        result = self.plan(None)
        self.assertIn("recovery-fixture", result["recommended_local_checks"])
        self.assertEqual(result["scope"], "FULL_OR_UNKNOWN")
        self.assertIn("quality-gate", result["required_gate"])

    def test_native_recovery_source_still_recommends_fixture(self):
        self.assertIn("recovery-fixture",
                      self.plan(["internal/install/stage_recovery.go"])["recommended_local_checks"])

    def test_every_registered_ci_fixture_is_nonempty_runner(self):
        for name in verification.CI_FIXTURE_INPUTS:
            command = verification.CHECKS[name]
            self.assertEqual(command[:2], ("python", "dev/harness/check_runner.py"))
            self.assertTrue((ROOT / "scripts" / command[2]).is_file(), command)

    def test_whitespace_commands_cover_distinct_layers(self):
        review = self.plan(["dev/README.md"])["whitespace_review"]
        self.assertEqual(review["committed"][:4], ["git", "diff", "--check", "a" * 40])
        self.assertEqual(review["staged"], ["git", "diff", "--cached", "--check"])
        self.assertEqual(review["unstaged"], ["git", "diff", "--check"])
        with patch.object(verification, "changed_paths", return_value=(None, None)):
            self.assertIsNone(verification.plan(ROOT)["whitespace_review"]["committed"])

    def test_historical_eof_failure_reproduces_without_format_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.run(["git", "-C", tmp, *args], capture_output=True, text=True)
            self.assertEqual(git("init", "-q").returncode, 0)
            p = root / "note.md"
            p.write_text("# Note\n")
            self.assertEqual(git("add", ".").returncode, 0)
            commit = ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm"]
            self.assertEqual(git(*commit, "base").returncode, 0)
            p.write_text("# Note\n\n")
            self.assertEqual(git("add", ".").returncode, 0)
            self.assertEqual(git(*commit, "new").returncode, 0)
            result = git("diff", "--check", "HEAD^", "HEAD")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("new blank line at EOF", result.stdout)


if __name__ == "__main__":
    unittest.main()
