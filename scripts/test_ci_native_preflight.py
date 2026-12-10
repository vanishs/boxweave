"""Regression for the source-only CI preflight groups."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import ci_native_preflight as preflight

ROOT = Path(__file__).resolve().parents[1]


class NativePreflightTests(unittest.TestCase):
    def test_exact_original_groups_and_workflow_routes(self):
        expected = {
            "n2": ("test_pr191_n2_evidence_identity", "test_pr191_s2_witness_map",
                   "test_pr191_ci_apt_sources", "test_pr191_ci_apt_stage"),
            "s25": ("test_pr191_s25_evidence_check", "test_pr191_s2_witness_map",
                    "test_pr191_ci_apt_sources", "test_pr191_s25_scoped_setup",
                    "test_pr191_s25_dual_auth", "test_pr191_s25_apt_refresh"),
            "s2-crosswalk": ("test_pr191_s2_witness_map", "test_pr191_s2_ci_gate"),
        }
        for name, tests in expected.items():
            self.assertEqual(preflight.PROFILES[name]["tests"], tests)
        self.assertEqual(preflight.PROFILES["n2"]["shell"], ("n2_installed_lifecycle.sh",))
        self.assertEqual(preflight.PROFILES["s25"]["shell"], (
            "pr191_s25_evidence_check.sh", "s25_bridgehead_lab.sh",
            "s25_inner_setup.sh", "pr191_s25_scoped_setup.sh"))
        self.assertEqual(preflight.PROFILES["s25"]["compile"], (
            "s25_independent_verifier.py", "s25_simwan6.py",
            "s25_r12_foreign_l1.py", "s25_dual_auth.py"))
        self.assertEqual(preflight.PROFILES["s2-syntax"]["shell"], (
            "accept_s2_native.sh", "s2_exec_gc_installed_review.sh",
            "s2_p0_native_sqlite_fault.sh", "s2_p0_unknown_review.sh",
            "s2_p0_unbound_create_review.sh", "s2_p1_stop_delete_fault.sh",
            "s2_p1_token_inflight.sh", "s2_p1_two_controllers.sh",
            "s2_p1_private_read_inflight.sh", "s2_p1_bound_create_receipt_fault.sh",
            "s2_p2_malformed_exec_fault.sh", "s2_p2_alternate_pool.sh",
            "s2_p1_operation_list_boundary.sh", "s2_p1_native_create_delete_overlap.sh",
            "s2_p1_simulated_wan_lab.sh"))
        self.assertEqual(preflight.PROFILES["s2-syntax"]["ast"], ("s2_p3_evidence_audit.py",))
        for workflow, profile, following in (
            ("v1-n2-installed-lifecycle.yml", "n2", 'sh scripts/n2_installed_lifecycle.sh | tee'),
            ("v1-pr191-s25-scoped.yml", "s25", "go build -o"),
            ("v1-s2-native.yml", "s2-crosswalk", "scripts/pr191_s2_ci_gate.py --dag"),
            ("v1-s2-native.yml", "s2-syntax", "scripts/test_s2_p3_evidence_audit.py"),
        ):
            text = (ROOT / ".github/workflows" / workflow).read_text()
            command = "python3 scripts/ci_native_preflight.py " + profile
            self.assertEqual(text.count(command), 1)
            self.assertLess(text.index(command), text.index(following, text.index(command)))

    def test_real_shell_and_python_syntax_fail_before_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            for name in preflight.PROFILES["s25"]["shell"]:
                (scripts / name).write_text("exit 0\n")
            for name in preflight.PROFILES["s25"]["compile"]:
                (scripts / name).write_text("pass\n")
            broken = scripts / "s25_inner_setup.sh"
            broken.write_text("if then\n")
            with self.assertRaises(subprocess.CalledProcessError):
                preflight.run("s25", root)
            broken.write_text("exit 0\n")
            (scripts / "s25_simwan6.py").write_text("def bad(:\n")
            with self.assertRaises(SyntaxError):
                preflight.run("s25", root)

    def test_test_failure_propagates_and_exact_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            for name in preflight.PROFILES["s2-crosswalk"]["tests"]:
                (scripts / (name + ".py")).write_text(
                    "import unittest\nfrom pathlib import Path\n"
                    "class Fixture(unittest.TestCase):\n"
                    "    def test_root(self):\n"
                    "        self.assertTrue(Path('VERSION').is_file())\n")
            (root / "VERSION").write_text("fixture\n")
            preflight.run("s2-crosswalk", root)
            (root / "VERSION").unlink()
            with self.assertRaises(subprocess.CalledProcessError):
                preflight.run("s2-crosswalk", root)

    def test_unknown_profile_rejected_before_commands(self):
        with patch.object(preflight.subprocess, "run") as execute:
            with self.assertRaises(KeyError):
                preflight.run("unknown")
            execute.assert_not_called()
        result = subprocess.run([sys.executable, str(ROOT / "scripts/ci_native_preflight.py"), "unknown"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("NATIVE_PREFLIGHT=", result.stdout)


if __name__ == "__main__":
    unittest.main()
