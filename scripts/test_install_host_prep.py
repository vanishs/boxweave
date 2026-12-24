"""Offline host-preparation helpers; never apply host changes."""
import unittest

import install_core as core


class HostPrepHelperTests(unittest.TestCase):
    def test_first_wave_suites(self):
        self.assertEqual(core.first_wave_suite({"ID": "ubuntu", "VERSION_ID": "24.04"}), "noble")
        self.assertEqual(core.first_wave_suite({"ID": "ubuntu", "VERSION_ID": "26.04"}), "resolute")
        self.assertEqual(core.first_wave_suite({"ID": "debian", "VERSION_ID": "12"}), "bookworm")
        self.assertEqual(core.first_wave_suite({"ID": "debian", "VERSION_ID": "13"}), "trixie")
        self.assertIsNone(core.first_wave_suite({"ID": "fedora", "VERSION_ID": "41"}))

    def test_incus_version_floor(self):
        self.assertTrue(core.incus_version_supported("7.5"))
        self.assertTrue(core.incus_version_supported("Client version: 7.8\nServer version: 7.8"))
        self.assertTrue(core.incus_version_supported("1:7.8-ubuntu24.04-2026121800"))
        self.assertFalse(core.incus_version_supported("6.0.5"))
        self.assertFalse(core.incus_version_supported("7.0.2"))
        self.assertFalse(core.incus_version_supported(""))

    def test_choose_storage_prefers_btrfs_then_quota_mounts(self):
        rows = [
            {"mount": "/", "fstype": "ext4", "score": 50, "reason": "ext4", "free": 8 << 30},
            {"mount": "/data", "fstype": "ext4", "score": 200, "reason": "ext4-project-quota", "free": 20 << 30},
            {"mount": "/fast", "fstype": "btrfs", "score": 300, "reason": "btrfs", "free": 10 << 30},
        ]
        chosen = core.choose_storage(sorted(rows, key=lambda row: (row["score"], row["free"]), reverse=True))
        self.assertEqual(chosen["driver"], "btrfs")
        self.assertEqual(chosen["source"], "/fast/incus")
        quota = core.choose_storage([rows[1], rows[0]])
        self.assertEqual(quota["driver"], "dir")
        self.assertEqual(quota["source"], "/data/incus")
        root = core.choose_storage([{"mount": "/", "fstype": "btrfs", "score": 300, "reason": "btrfs", "free": 8 << 30}])
        self.assertEqual(root["driver"], "btrfs")
        self.assertEqual(root["source"], "/var/lib/incus/storage-pools/default")
        zfs = core.choose_storage([{"mount": "/tank", "fstype": "zfs", "score": 250, "reason": "zfs-quota", "free": 8 << 30}])
        self.assertEqual(zfs["driver"], "dir")
        self.assertEqual(zfs["source"], "/tank/incus")
        self.assertEqual(core.choose_storage([])["reason"], "fallback-dir")


if __name__ == "__main__":
    unittest.main()
