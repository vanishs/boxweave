"""Synthetic shape fixtures are not installed lifecycle acceptance."""
from copy import deepcopy
import unittest

import host_shares_check as check

UUID = "03236547-9abc-4def-8234-0123456789ab"
OTHER = "13236547-9abc-4def-8234-0123456789ab"


def fixture(enabled=False):
    project = {"name": "user-1001", "config": {"restricted": "true",
               "restricted.devices.disk": "allow" if enabled else "managed",
               "restricted.devices.disk.paths": str(check.VIEWS) if enabled else "/home/boxweave"}}
    devices = {"root": {"type": "disk", "pool": "default", "path": "/"}}
    if enabled:
        devices[check.DEVICE] = {"type": "disk", "source": str(check.VIEWS / UUID), "path": "/mnt/shares",
                                 "readonly": "false", "recursive": "true", "propagation": "rslave", "required": "true"}
    instance = {"project": project["name"], "config": {"volatile.uuid": UUID},
                "devices": devices, "expanded_devices": deepcopy(devices)}
    return project, [instance]


class SharesCheck(unittest.TestCase):
    def test_managed_and_enabled(self):
        self.assertEqual(check.check_inventory(*fixture(), "managed", set()), set())
        self.assertEqual(check.check_inventory(*fixture(True), "shares", {UUID}), {UUID})

    def test_inexact_policy(self):
        p, boxes = fixture(True)
        p["config"]["restricted.devices.disk.paths"] += "/"
        with self.assertRaisesRegex(ValueError, "POLICY_MISMATCH"):
            check.check_inventory(p, boxes, "shares", {UUID})

    def test_wrong_generation_or_flags(self):
        for key, value in [("source", str(check.VIEWS / OTHER)), ("readonly", "true"), ("recursive", "false")]:
            p, boxes = fixture(True)
            boxes[0]["expanded_devices"][check.DEVICE][key] = value
            with self.assertRaisesRegex(ValueError, "DEVICE_MISMATCH"):
                check.check_inventory(p, boxes, "shares", {UUID})

    def test_foreign_disk_and_inherited_share(self):
        p, boxes = fixture()
        boxes[0]["expanded_devices"]["foreign"] = {"type": "disk", "source": "/tmp", "path": "/"}
        with self.assertRaisesRegex(ValueError, "FOREIGN_HOST_DISK"):
            check.check_inventory(p, boxes, "managed", set())
        p, boxes = fixture(True)
        del boxes[0]["devices"][check.DEVICE]
        with self.assertRaisesRegex(ValueError, "DEVICE_MISMATCH"):
            check.check_inventory(p, boxes, "shares", {UUID})

    def test_expected_generation_inventory(self):
        with self.assertRaisesRegex(ValueError, "INVENTORY_MISMATCH"):
            check.check_inventory(*fixture(True), "shares", set())

    def test_overlapping_volume(self):
        for path in ("/mnt", "/mnt/shares", "/mnt/shares/child", "/", "/mnt/../mnt/shares", "relative"):
            p, boxes = fixture(True)
            boxes[0]["expanded_devices"]["volume"] = {"type": "disk", "pool": "default", "source": "vol", "path": path}
            with self.assertRaisesRegex(ValueError, "DISK_PATH_CONFLICT"):
                check.check_inventory(p, boxes, "shares", {UUID})
        p, boxes = fixture(True)
        boxes[0]["expanded_devices"]["volume"] = {"type": "disk", "pool": "default", "source": "vol", "path": "/mnt/shares-other"}
        check.check_inventory(p, boxes, "shares", {UUID})

    def test_escaped_mount_and_peer_collision(self):
        view = str(check.VIEWS / UUID)
        root = f"2 1 0:1 / {view} ro,nosuid,nodev shared:1 - tmpfs none rw\n"
        child = f"3 2 0:1 / {view}/a\\040b ro,nosuid,nodev shared:2 - tmpfs none rw\n"
        check.check_mounts(root + child, {UUID})
        for extra in (child.replace("shared:2", "shared:1"),
                      "4 1 0:1 / /foreign ro,nosuid,nodev shared:2 - tmpfs none rw\n",
                      child.replace("3 2", "4 2"),
                      f"4 1 0:1 / {check.VIEWS} rw - tmpfs none rw\n"):
            with self.assertRaises(ValueError):
                check.check_mounts(root + child + extra, {UUID})

    def test_mount_flags_and_submounts(self):
        view = str(check.VIEWS / UUID)
        good = f"2 1 0:1 / {view} ro,nosuid,nodev shared:1 - tmpfs none rw\n"
        check.check_mounts(good, {UUID})
        child = good.replace(view, view + "/child").replace("2 1", "3 2").replace("shared:1", "shared:2")
        check.check_mounts(good + child, {UUID})
        for bad in [good.replace("ro,nosuid", "rw,nosuid"),
                    good.replace("shared:1", "master:1"),
                    good + child.replace("ro,nosuid", "rw,nosuid")]:
            with self.assertRaises(ValueError):
                check.check_mounts(bad, {UUID})
        with self.assertRaisesRegex(ValueError, "INVENTORY_MISMATCH"):
            check.check_mounts("", {UUID})


if __name__ == "__main__":
    unittest.main()
