"""Bounded offline tests for source and actual linked-module license admission."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import release_licenses as licenses


class ReleaseLicenseTests(unittest.TestCase):
    def test_tracked_exact_source_and_legacy_absence(self):
        root = licenses.ROOT
        inventory, bundle = licenses.load_source(root, required=True)
        self.assertEqual(inventory["bundle_sha256"], hashlib.sha256(bundle).hexdigest())
        for arch in licenses.ARCHES:
            self.assertIn("github.com/cyphar/filepath-securejoin", inventory["modules"][arch])
            self.assertIn("github.com/rootless-containers/proto/go-proto", inventory["modules"][arch])
        self.assertIn(b"BoxWeave / LICENSE", bundle)
        self.assertIn(b"MPL-2.0 covered files", bundle)
        self.assertIn(b"rootlesscontainers.pb.go license header", bundle)
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp)
            self.assertIsNone(licenses.load_source(old))
            with self.assertRaisesRegex(ValueError, "missing required"):
                licenses.load_source(old, required=True)
            (old / "scripts").mkdir()
            (old / "scripts/release_licenses.py").touch()
            with self.assertRaisesRegex(ValueError, "missing required"):
                licenses.load_source(old)

    def test_actual_build_info_refuses_missing_extra_replaced_and_wrong_arch(self):
        inventory = {"toolchain": "go1.26.10", "modules": {"amd64": {"example.org/dependency": "v1.2.3"}}}
        binary = Path("candidate")
        good = ("candidate: go1.26.10\n"
                "\tdep\texample.org/dependency\tv1.2.3\th1:fixture\n"
                "\tbuild\tGOOS=linux\n\tbuild\tGOARCH=amd64\n\tbuild\tCGO_ENABLED=1\n")
        with patch.object(licenses, "check_source", return_value=inventory):
            for data in (good, good.replace("v1.2.3", "v1.2.4"),
                         good.replace("amd64", "arm64"), good.replace("CGO_ENABLED=1", "CGO_ENABLED=0"),
                         good + "\tdep\texample.org/extra\tv1.0.0\th1:fixture\n",
                         good + "\t=>\t./replacement\t(devel)\n"):
                with self.subTest(data=data), patch.object(licenses, "run_go", return_value=data.encode()):
                    if data == good:
                        licenses.check_binary(Path("."), binary, "amd64")
                    else:
                        with self.assertRaises(ValueError):
                            licenses.check_binary(Path("."), binary, "amd64")

    def test_exact_regeneration_drift_fails_without_rewriting_source(self):
        original = licenses.load_source(licenses.ROOT, required=True)
        with patch.object(licenses, "generate", return_value=(original[0], original[1] + b"changed")):
            with self.assertRaisesRegex(ValueError, "dependency/notice drift"):
                licenses.check_source(licenses.ROOT)
        self.assertEqual(licenses.load_source(licenses.ROOT, required=True), original)


if __name__ == "__main__":
    unittest.main()
