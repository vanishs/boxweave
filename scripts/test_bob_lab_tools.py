"""Offline regressions for nested-lab identity, pin and setup helpers."""
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from bob_candidate_pin import check_pin, write_pin
from bob_lab_identity import check, checkout_status, file_digest, observe

ROOT = Path(__file__).resolve().parents[1]


class LabIdentityTests(unittest.TestCase):
    def test_file_digest_and_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tool.sh"
            path.write_bytes(b"#!/bin/sh\necho ok\n")
            path.chmod(0o755)
            record = file_digest(path.resolve())
            self.assertEqual(record["size"], 18)
            self.assertEqual(record["mode"], "0755")
            report = observe(files=[path.resolve()])
            matched = check(report, expect_sha256=record["sha256"], expect_mode="0755")
            self.assertEqual(matched["verdict"], "MATCH")
            mismatched = check(report, expect_sha256="0" * 64, expect_mode="0644")
            self.assertEqual(mismatched["verdict"], "MISMATCH")
            self.assertEqual(mismatched["mismatches"], ["sha256", "mode"])

    def test_checkout_status_missing_dirty_and_wrong_commit(self):
        missing = checkout_status(Path("/no/such/lab-checkout"), "a" * 40)
        self.assertEqual(missing["status"], "MISSING")
        self.assertFalse(missing["build_ready"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "lab@example.test"],
                           cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "lab"],
                           cwd=root, check=True, capture_output=True)
            (root / "VERSION").write_text("1.8.0\n", encoding="utf-8")
            subprocess.run(["git", "add", "VERSION"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True,
                           capture_output=True)
            head = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
            matched = checkout_status(root, head)
            self.assertEqual(matched["status"], "MATCH")
            self.assertTrue(matched["build_ready"])
            wrong = checkout_status(root, "b" * 40)
            self.assertEqual(wrong["status"], "WRONG_COMMIT")
            (root / "dirty").write_text("x\n", encoding="utf-8")
            dirty = checkout_status(root, head)
            self.assertEqual(dirty["status"], "DIRTY")
            self.assertFalse(dirty["build_ready"])

    def test_cli_rejects_relative_file(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/bob_lab_identity.py"), "--file", "relative"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("canonical absolute path required", proc.stderr)


class CandidatePinTests(unittest.TestCase):
    def test_write_and_check_detect_wrapper_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            binary = base / "boxweave"
            wrapper = base / "install.sh"
            receipt = base / "pin.json"
            binary.write_bytes(b"candidate-bytes")
            wrapper.write_bytes(b"wrapper-bytes")
            written = write_pin(binary.resolve(), wrapper.resolve(), "a" * 40, receipt.resolve())
            self.assertEqual(written["commit"], "a" * 40)
            matched = check_pin(receipt.resolve(), expect_commit="a" * 40)
            self.assertEqual(matched["verdict"], "MATCH")
            wrapper.write_bytes(b"changed-wrapper")
            mismatched = check_pin(receipt.resolve())
            self.assertEqual(mismatched["verdict"], "MISMATCH")
            self.assertIn("wrapper", mismatched["mismatches"])

    def test_write_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            binary = base / "boxweave"
            wrapper = base / "install.sh"
            receipt = base / "pin.json"
            binary.write_bytes(b"candidate-bytes")
            wrapper.write_bytes(b"wrapper-bytes")
            write_pin(binary.resolve(), wrapper.resolve(), "b" * 40, receipt.resolve())
            with self.assertRaises(FileExistsError):
                write_pin(binary.resolve(), wrapper.resolve(), "b" * 40, receipt.resolve())


class SetupScriptTests(unittest.TestCase):
    def test_usage_and_syntax(self):
        scripts = (
            "bob_nested_host_setup.sh",
            "bob_lab_service_identity.sh",
            "bob_lab_image.sh",
            "bob_lab_build.sh",
            "bob_inner_token.sh",
        )
        for name in scripts:
            path = ROOT / "scripts" / name
            self.assertTrue(path.is_file())
            self.assertTrue(path.stat().st_mode & stat.S_IXUSR)
            subprocess.run(["sh", "-n", str(path)], check=True)
            proc = subprocess.run(["sh", str(path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("usage:", proc.stderr)

    def test_service_identity_refuses_nonroot_and_keeps_layout_v2_steps(self):
        path = ROOT / "scripts" / "bob_lab_service_identity.sh"
        text = path.read_text(encoding="utf-8")
        self.assertIn("useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave", text)
        self.assertIn("unix.socket.user", text)
        self.assertIn("runuser -u boxweave -- incus project list", text)
        self.assertNotIn("incus-admin", text)
        proc = subprocess.run(
            ["sh", str(path), "--exact-new-layout-v2"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("root required", proc.stderr)


if __name__ == "__main__":
    unittest.main()
