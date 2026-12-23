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
        result = self.plan([".agents/skills/boxweave-verification/references/ci-recovery.md"])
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
            ("scripts/pr191_s2_witness_map.json", {"ci-s2-gate-fixture", "ci-s2-witness-fixture", "ci-s2-dag-fixture"}),
        ):
            with self.subTest(path=path):
                result = self.plan([path])
                self.assertEqual({x for x in result["recommended_local_checks"] if x.startswith("ci-")}, expected)

    def test_s1_to_s5_script_checks_follow_actual_inputs(self):
        # Compare independently selected examples, not the registry itself.
        for path, expected in (
            ("scripts/bob_pipeline.py", {"bob-fixtures"}),
            ("scripts/bob_lab_build.sh", {"bob-fixtures"}),
            ("scripts/test_bob_wrapper_receipts.py", {"bob-fixtures"}),
            ("scripts/mcp_catalog_diff.py", {"mcp-catalog-fixtures"}),
            ("scripts/test_mcp_catalog_diff.py", {"mcp-catalog-fixtures"}),
            ("scripts/install_core.py", {"installer-wrapper-fixture", "release-manifest-fixture", "stable-gate-fixture", "schema-evolution-demo-fixture", "bob-fixtures"}),
            ("scripts/generate_install_wrapper.py", {"installer-wrapper-fixture", "release-manifest-fixture", "stable-gate-fixture", "schema-evolution-demo-fixture", "bob-fixtures"}),
            ("scripts/uninstall_core.py", {"uninstaller-fixture", "release-manifest-fixture", "stable-gate-fixture", "bob-fixtures"}),
            ("scripts/release_request.py", {"release-fixtures"}),
            ("scripts/v1_stable_gate.py", {"stable-gate-fixture", "release-fixtures"}),
            ("scripts/v1_release_manifest.py", {"release-manifest-fixture", "stable-gate-fixture", "release-fixtures"}),
            ("scripts/ci_native_preflight.py", {"ci-native-preflight-fixture"}),
            ("scripts/ci_test_git.py", {"scope", "ci-source-fixture", "ci-source-checks-fixture"}),
        ):
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), path)
                result = self.plan([path])
                self.assertTrue(expected <= set(result["recommended_local_checks"]), result)
                self.assertEqual(result["status"], "PLAN_ONLY")
        for path in ("docs/development/README.md", "docs/history/scripts/bob_pipeline.py",
                     "docs/history/scripts/bob_lab_build.sh", "scripts/archive/mcp_catalog_diff.py",
                     "scripts/unrelated.py", "docs/history/release_request.py"):
            with self.subTest(path=path):
                self.assertEqual(self.plan([path])["recommended_local_checks"], ["scope", "format"])
        for name, pattern in (("bob-fixtures", "test_bob_*.py"),
                              ("mcp-catalog-fixtures", "test_mcp_catalog_*.py"),
                              ("release-fixtures", "test_release_*.py")):
            self.assertEqual(verification.CHECKS[name], ("python", "dev/harness/check_runner.py", pattern))
            self.assertTrue(list((ROOT / "scripts").glob(pattern)))

    def test_schema_demo_and_witness_sources_select_checks(self):
        for path in ("scripts/schema_evolution_demo.py", "scripts/schema_evolution_installed.py",
                     "internal/state/schema_migration_pair.go",
                     "tests/schema_evolution/demo_roundtrip_test.go.demo"):
            self.assertTrue((ROOT / path).is_file(), path)
            self.assertIn("schema-evolution-demo-fixture", self.plan([path])["recommended_local_checks"])
        for path in ("scripts/pr191_scoped_schema_refusal.py", "scripts/pr191_n2_installed_gate.sh",
                     "internal/state/store.go"):
            self.assertIn("ci-s2-witness-fixture", self.plan([path])["recommended_local_checks"])
        self.assertNotIn("schema-evolution-demo-fixture", self.plan(["docs/development/SCHEMA_EVOLUTION_PLAN.md"])["recommended_local_checks"])

    def test_s2_dag_follows_actual_fixture_inputs(self):
        # Independent expected input list, not iteration over the registry itself.
        for path in (
            "scripts/test_pr191_s2_dag.py", "scripts/pr191_s2_ci_gate.py",
            "scripts/pr191_s2_witness_map.py", "scripts/pr191_s2_witness_map.json",
            "scripts/test_pr191_s2_witness_map.py", "scripts/pr191_n2_evidence_identity.py",
            "scripts/s2_p3_evidence_audit.py", "scripts/s2_p3_scoped_acceptance.json",
            "scripts/ci_job_history.py", "scripts/release_candidate.py",
            "scripts/release_artifact_fetch.py", ".github/workflows/v1-s2-native.yml",
            ".github/workflows/v1-n2-installed-lifecycle.yml",
            ".github/workflows/v1-pr191-s25-scoped.yml",
        ):
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), path)
                result = self.plan([path])
                self.assertIn("ci-s2-dag-fixture", result["recommended_local_checks"])
                self.assertEqual(result["status"], "PLAN_ONLY")
        for path in ("docs/development/S2_DAG.md", "scripts/unrelated_dag.py",
                     ".agents/skills/boxweave-verification/references/native-lanes.md"):
            with self.subTest(path=path):
                self.assertNotIn("ci-s2-dag-fixture", self.plan([path])["recommended_local_checks"])
        self.assertEqual(verification.CHECKS["ci-s2-dag-fixture"],
                         ("python", "dev/harness/check_runner.py", "test_pr191_s2_dag.py"))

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
