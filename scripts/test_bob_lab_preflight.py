"""Offline regressions for HEAD-delta and lab preflight classifiers."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from bob_lab_delta import classify, classify_paths
from bob_lab_preflight import classify_ipv6, classify_receiver

ROOT = Path(__file__).resolve().parents[1]


class DeltaTests(unittest.TestCase):
    def test_docs_only_reuses_installed_and_source_rebuilds(self):
        docs = classify(
            installed_commit="a" * 40, product_head="b" * 40,
            paths=["docs/design/NETWORK.md"],
            installed_digest="c" * 64, hosted_digest="d" * 64)
        self.assertEqual(docs["delta"], "DOCS_ONLY")
        self.assertEqual(docs["action"], "REUSE_INSTALLED")
        self.assertTrue(docs["reuse_installed"])
        tooling = classify_paths(["scripts/bob_lab_delivery.py", "docs/development/LAB_TOOLS.md"])
        self.assertEqual(tooling, "TOOLING_ONLY")
        self.assertEqual(classify_paths(["scripts/test_bwdev_discovery.py",
                                         "dev/harness/context.py"]),
                         "TOOLING_ONLY")
        self.assertEqual(classify_paths(["scripts/test_bwdev_bob.py"]), "TOOLING_ONLY")
        source = classify(
            installed_commit="a" * 40, product_head="b" * 40,
            paths=["internal/controller.go"])
        self.assertEqual(source["action"], "REBUILD")
        self.assertEqual(source["verdict"], "MISMATCH")
        hosted = classify(
            installed_commit="a" * 40, product_head="a" * 40,
            paths=[], hosted_digest="d" * 64)
        self.assertEqual(hosted["verdict"], "OPEN")
        self.assertIn("hosted_digest_is_not_lab_identity", hosted["gaps"])

    def test_cli_rejects_moved_head_without_paths(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/bob_lab_delta.py"),
             "--installed-commit", "a" * 40, "--product-head", "b" * 40],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("changed paths required", proc.stderr)


class PreflightTests(unittest.TestCase):
    def test_shared_receiver_and_public_ipv6_open(self):
        shared = classify_receiver({
            "controller_boot_id": "boot-a",
            "receiver_boot_id": "boot-a",
            "receiver_address": "192.0.2.8",
            "reachable": True,
            "survives_reboot": False,
        }, ["10.249.1.0/24"])
        self.assertEqual(shared["verdict"], "BLOCKED")
        self.assertIn("shared_boot_identity", shared["reasons"])
        self.assertFalse(shared["reboot"])
        independent = classify_receiver({
            "controller_boot_id": "boot-a",
            "receiver_boot_id": "boot-b",
            "receiver_address": "192.0.2.8",
            "reachable": True,
            "survives_reboot": True,
        }, ["10.249.1.0/24", "fd42:13bd:c9f1:24a3::/64"])
        self.assertEqual(independent["verdict"], "MATCH")
        protected = classify_receiver({
            "controller_boot_id": "boot-a",
            "receiver_boot_id": "boot-b",
            "receiver_address": "10.249.1.19",
            "reachable": True,
            "survives_reboot": True,
        }, ["10.249.1.0/24"])
        self.assertEqual(protected["verdict"], "BLOCKED")
        different_only = classify_receiver({
            "controller_boot_id": "boot-a",
            "receiver_boot_id": "boot-b",
            "receiver_address": "192.0.2.8",
            "reachable": True,
            "survives_reboot": False,
        }, ["10.249.1.0/24"])
        self.assertEqual(different_only["verdict"], "OPEN")
        self.assertIn("different_boot_id_is_not_independence", different_only["gaps"])
        ipv6 = classify_ipv6({
            "has_global_address": True,
            "has_default_route": True,
            "has_aaaa": True,
            "curl6_exit": 7,
        })
        self.assertEqual(ipv6["verdict"], "OPEN")
        self.assertFalse(ipv6["guest_denial"])
        self.assertIn("upstream_unavailable", ipv6["reasons"])
        self.assertFalse(ipv6["retry_unavailable_upstream"])

    def test_cli_requires_protected_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "obs.json"
            path.write_text(json.dumps({
                "controller_boot_id": "boot-a",
                "receiver_boot_id": "boot-b",
                "receiver_address": "192.0.2.8",
                "reachable": True,
                "survives_reboot": True,
            }), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/bob_lab_preflight.py"),
                 "receiver", "--observation", str(path.resolve())],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("protected prefix required", proc.stderr)


if __name__ == "__main__":
    unittest.main()
