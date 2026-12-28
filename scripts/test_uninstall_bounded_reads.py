"""Offline short-read regression checks. No host retirement operations."""
import io
import stat
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import uninstall_core as u


class ShortReadTests(unittest.TestCase):
    def read(self, raw, width, cap=64, reader=None):
        stream = io.BytesIO(raw)
        def read(fd, n):
            self.assertEqual(fd, 71)
            self.assertGreater(n, 0)
            self.assertLessEqual(n, cap + 1 - stream.tell())
            return stream.read(min(width, n))
        with patch.object(u, "checked_file", return_value=True), patch.object(u.os, "open", return_value=71), \
                patch.object(u.os, "read", side_effect=read), patch.object(u.os, "close") as close:
            try:
                return reader() if reader else u.read_json(Path("manifest"), cap)
            finally:
                close.assert_called_once_with(71)

    def test_complete(self):
        for width in (1, 2, 64):
            with self.subTest(width=width):
                self.assertEqual(self.read(b'{"a":1}', width, 7), {"a": 1})

    def test_multi_chunk_manifest(self):
        raw = b'{"item":"' + b'x' * 70000 + b'"}'
        self.assertEqual(len(self.read(raw, 65536, len(raw))["item"]), 70000)

    def test_trailing(self):
        with self.assertRaises(ValueError):
            self.read(b'{}garbage', 2)

    def test_growth(self):
        with self.assertRaises(u.UninstallError):
            self.read(b'{} ', 2, 2)

    def test_control(self):
        with self.assertRaises(u.UninstallError):
            self.read(b'[]', 64)
        with patch.object(u, "checked_file", return_value=None):
            self.assertIsNone(u.read_json(Path("missing")))

    def test_policy(self):
        path = MagicMock()
        path.parents = []
        data = b"approved policy"
        info = SimpleNamespace(st_dev=1, st_ino=1, st_mode=stat.S_IFREG | 0o644, st_uid=0, st_gid=0,
                               st_nlink=1, st_size=len(data), st_mtime_ns=1, st_ctime_ns=1)
        path.lstat.return_value = info
        with patch.object(u, "command", return_value=("lxc", 0)), patch.object(Path, "read_text", return_value="0 100000 65536"), \
                patch.object(u, "LXC_SERVICE_DROPIN", path), patch.object(u.os, "fstat", return_value=info), \
                patch.object(u, "LXC_SERVICE_DROPIN_SHAS", {u.sha(data)}):
            self.assertEqual(self.read(data, 2, 4096, u.lxc_retirement_policy)["sha256"], u.sha(data))
            info.st_size = len(data) + 1
            with self.assertRaises(u.UninstallError):
                self.read(data, len(data), 4096, u.lxc_retirement_policy)
            with self.assertRaises(u.UninstallError):
                self.read(data + b"!", len(data), 4096, u.lxc_retirement_policy)


if __name__ == "__main__":
    unittest.main()
