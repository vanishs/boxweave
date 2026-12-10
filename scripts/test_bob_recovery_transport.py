"""Offline byte-transport regression using a harmless Python child only.

No installed controller, native action, credential, or fault fixture is used.
These tests do not establish installed recovery acceptance.
"""
import hashlib
from pathlib import Path
import stat
import sys
import tempfile
import unittest

from bob_workspace import invoke


class RecoveryTransportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        # Synthetic data intentionally retains spacing and non-ASCII bytes.
        self.payload = '{ "fixture": "review transport", "note": "测试" }\n'.encode("utf-8")

    def run_child(self, name, code, timeout=5):
        return invoke(self.root, [sys.executable, "-I", "-B", "-c", code],
                      self.root / name, timeout=timeout, input_bytes=self.payload)

    def test_original_bytes_and_private_log(self):
        row = self.run_child("copy.log",
                             "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())")
        log = self.root / "copy.log"
        self.assertEqual((row["verdict"], row["exit_code"]), ("PASS", 0))
        self.assertEqual(log.read_bytes(), self.payload)
        self.assertEqual(hashlib.sha256(log.read_bytes()).digest(),
                         hashlib.sha256(self.payload).digest())
        self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)

    def test_nonzero_child_exit_is_not_success(self):
        row = self.run_child("fail.log",
                             "import sys; sys.stdin.buffer.read(); sys.exit(7)")
        self.assertEqual((row["verdict"], row["exit_code"]), ("FAIL", 7))

    def test_existing_output_is_not_overwritten(self):
        log = self.root / "existing.log"
        log.write_bytes(b"original evidence")
        with self.assertRaises(FileExistsError):
            self.run_child("existing.log", "print('unexpected')")
        self.assertEqual(log.read_bytes(), b"original evidence")

    def test_timeout_keeps_original_log(self):
        row = self.run_child("timeout.log",
                             "import time; time.sleep(10)", timeout=0.1)
        self.assertEqual((row["verdict"], row["exit_code"]), ("TIMEOUT", None))
        self.assertTrue((self.root / "timeout.log").is_file())


if __name__ == "__main__":
    unittest.main()
