"""Offline regressions for reviewed install reseal and inner MCP receipt use."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bob_lab_install import copied_binary, parse_plan, refuse_unverified
from bob_inner_mcp import receipt_path

ROOT = Path(__file__).resolve().parents[1]


class InstallHelperTests(unittest.TestCase):
    def test_parse_plan_keeps_review_digests(self):
        fields = parse_plan(
            "host_machine_id_sha256=" + "a" * 64 + "\n"
            "scoped_fresh_review_sha256=" + "b" * 64 + "\n"
            "project=user-1001\n"
            "host_prep_sha256=" + "c" * 64 + "\nPLAN_ONLY\n")
        self.assertEqual(fields["project"], "user-1001")
        self.assertEqual(fields["scoped_fresh_review_sha256"], "b" * 64)
        self.assertEqual(fields["host_prep_sha256"], "c" * 64)

    def test_refuse_unverified_commit(self):
        with patch("bob_lab_install.build_commit", return_value="unverified"):
            with self.assertRaises(ValueError) as raised:
                refuse_unverified(Path("/tmp/boxweave"), "c" * 40)
            self.assertIn("unverified", str(raised.exception))

    def test_copied_binary_requires_service(self):
        pin = {"binary": {"sha256": "d" * 64}}
        with patch("bob_lab_install.INSTALLED") as installed, \
                patch("bob_lab_install.build_commit", return_value="e" * 40), \
                patch("bob_lab_install.observe", return_value={"binary": {}}), \
                patch("bob_lab_install.check", return_value={"verdict": "MATCH", "mismatches": []}), \
                patch("bob_lab_install.service_active", return_value=False):
            installed.is_file.return_value = True
            self.assertTrue(copied_binary(pin, "e" * 40))

    def test_upgrade_allows_existing_installed_controller(self):
        pin = {"binary": {"sha256": "d" * 64}}
        with patch("bob_lab_install.INSTALLED") as installed, \
                patch("bob_lab_install.build_commit", return_value="a" * 40), \
                patch("bob_lab_install.service_active", return_value=True):
            installed.is_file.return_value = True
            self.assertFalse(copied_binary(pin, "e" * 40, "upgrade"))

    def test_cli_requires_owned_lab_flag(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/bob_lab_install.py"),
             "--pin", "/tmp/pin.json", "--expect-commit", "f" * 40],
            cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)


class InnerMcpTests(unittest.TestCase):
    def test_receipt_must_be_absolute(self):
        with self.assertRaises(ValueError):
            receipt_path("relative.receipt")

    def test_cli_never_prints_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt = Path(tmp) / "token.receipt"
            receipt.write_text("id=" + "a" * 32 + " expires=2026-12-23T00:00:00Z\n"
                               "token=super-secret-token-value\n")
            receipt.chmod(0o600)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/bob_inner_mcp.py"),
                 "--exact-installed-lab", "--receipt", str(receipt.resolve()),
                 "host-status"],
                cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("super-secret-token-value", proc.stdout)
            self.assertNotIn("super-secret-token-value", proc.stderr)


if __name__ == "__main__":
    unittest.main()
