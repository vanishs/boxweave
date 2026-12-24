"""Offline host-preparation helpers; never apply host changes."""
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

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

    def test_storage_candidates_skip_system_mounts_and_decode_octal(self):
        mountinfo = "\n".join((
            "21 1 8:1 / / rw,relatime - ext4 /dev/sda1 rw",
            "22 21 8:2 / /boot rw,relatime - ext4 /dev/sda2 rw",
            "23 21 8:3 / /home rw,relatime - ext4 /dev/sda3 rw",
            "24 21 8:4 / /mnt/my\\040disk rw,relatime - btrfs /dev/sdb1 rw",
            "25 21 8:5 / /data rw,relatime - ext4 /dev/sdc1 rw,prjquota",
            "26 21 8:1 / /var/lib/incus/storage-pools/default rw,relatime - btrfs /dev/sda1 rw",
            "27 21 8:1 / /mnt/shares rw,relatime - btrfs /dev/sda1 rw",
            "28 21 8:1 / /var/lib/boxweave rw,relatime - btrfs /dev/sda1 rw",
        ))
        free = {
            "/": 8 << 30,
            "/boot": 40 << 30,
            "/home": 40 << 30,
            "/mnt/my disk": 12 << 30,
            "/data": 10 << 30,
            "/var/lib/incus/storage-pools/default": 40 << 30,
            "/mnt/shares": 40 << 30,
            "/var/lib/boxweave": 40 << 30,
        }
        rows = core.storage_candidates(mountinfo, usage=lambda point: free[point])
        mounts = [row["mount"] for row in rows]
        self.assertNotIn("/boot", mounts)
        self.assertNotIn("/home", mounts)
        self.assertNotIn("/var/lib/incus/storage-pools/default", mounts)
        self.assertNotIn("/mnt/shares", mounts)
        self.assertNotIn("/var/lib/boxweave", mounts)
        self.assertEqual(rows[0]["mount"], "/mnt/my disk")
        self.assertEqual(rows[0]["fstype"], "btrfs")
        self.assertIn("/data", mounts)
        self.assertIn("/", mounts)

    def test_host_prep_digest_ignores_volatile_free_space(self):
        plan = {
            "os_id": "ubuntu",
            "storage": {"driver": "dir", "source": "", "mount": "/", "reason": "ext4", "free": 8 << 30},
            "incus_action": "install",
        }
        first = core.host_prep_digest(plan)
        plan["storage"]["free"] = 9 << 30
        self.assertEqual(first, core.host_prep_digest(plan))
        plan["storage"]["mount"] = "/data"
        self.assertNotEqual(first, core.host_prep_digest(plan))
        plan["incus_candidate"] = "1:7.8"
        mounted = core.host_prep_digest(plan)
        plan["incus_candidate"] = "1:7.9"
        self.assertEqual(mounted, core.host_prep_digest(plan))
        plan["zabbly_source"] = "ensure"
        self.assertNotEqual(mounted, core.host_prep_digest(plan))

    def test_stopped_incus_inventory_is_distinct_from_unavailable(self):
        with patch.object(core, "shutil_which", return_value="/usr/bin/incus"), \
                patch.object(core, "command_output", side_effect=core.InstallError("down")), \
                patch.object(core, "systemd_available", return_value=True), \
                patch.object(core, "incus_daemon_active", return_value=False):
            self.assertEqual(core.incus_inventory(), ("stopped", "stopped"))
        with patch.object(core, "shutil_which", return_value="/usr/bin/incus"), \
                patch.object(core, "command_output", side_effect=core.InstallError("down")), \
                patch.object(core, "systemd_available", return_value=True), \
                patch.object(core, "incus_daemon_active", return_value=True):
            self.assertEqual(core.incus_inventory(), (None, None))

    def test_gnupg_helper_accepts_installed_gpg_package(self):
        def fake_query(argv, **kwargs):
            name = argv[-1]
            installed = {"gpg": "install ok installed", "gnupg": "unknown ok not-installed"}
            if name not in installed and name != "zstd":
                return SimpleNamespace(returncode=1, stdout="")
            status = installed.get(name, "unknown ok not-installed")
            return SimpleNamespace(returncode=0, stdout=status)

        with patch.object(core.subprocess, "run", side_effect=fake_query):
            self.assertTrue(core.package_installed("gpg"))
            self.assertTrue(core.package_installed("gnupg"))
            self.assertFalse(core.package_installed("zstd"))

        def neither_installed(argv, **kwargs):
            return SimpleNamespace(returncode=0, stdout="unknown ok not-installed")

        with patch.object(core.subprocess, "run", side_effect=neither_installed):
            self.assertFalse(core.package_installed("gnupg"))
            self.assertFalse(core.package_installed("gpg"))

    def test_reuse_ensures_missing_zabbly_source_without_upgrade(self):
        with patch.object(core, "zabbly_source_ready", return_value=False):
            self.assertEqual(core.planned_zabbly_source("noble", "reuse"), "ensure")
        with patch.object(core, "zabbly_source_ready", return_value=True):
            self.assertEqual(core.planned_zabbly_source("noble", "reuse"), "present")
        self.assertEqual(core.planned_zabbly_source("noble", "install"), "install")
        self.assertEqual(core.planned_zabbly_source("", "reuse"), "unchanged")
        plan = {
            "os_id": "ubuntu", "os_version": "24.04", "nanny": True,
            "missing_packages": [], "incus_action": "reuse", "incus_current": "1:7.8",
            "incus_candidate": "",
            "storage": {"driver": "dir", "source": "/var/lib/incus/storage-pools/default",
                        "reason": "fallback-dir", "free": 8 << 30},
            "create_service_user": False, "host_prep_sha256": "a" * 64, "blockers": [],
            "apparmor_unix_features": "unchanged", "zabbly_source": "ensure",
        }
        out = StringIO()
        with patch.object(core.sys, "stdout", out):
            core.print_host_prep_plan(plan)
        text = out.getvalue()
        self.assertIn("zabbly_source=ensure", text)
        self.assertIn("without upgrading Incus", text)

    def test_prepared_first_wave_host_reuses_compatible_incus(self):
        with patch.object(core, "host_prep_journal", return_value=None), \
                patch.object(core.pwd, "getpwnam", return_value=Mock()), \
                patch.object(core.Path, "exists", return_value=True), \
                patch.object(core, "installed_incus_package_version", return_value="1:7.8"), \
                patch.object(core, "incus_version_supported", return_value=True), \
                patch.object(core, "first_wave_suite", return_value="noble"), \
                patch.object(core, "missing_host_packages", return_value=["nftables"]):
            self.assertTrue(core.host_prep_needed())
        with patch.object(core, "host_prep_journal", return_value=None), \
                patch.object(core.pwd, "getpwnam", return_value=Mock()), \
                patch.object(core.Path, "exists", return_value=True), \
                patch.object(core, "installed_incus_package_version", return_value="1:7.8"), \
                patch.object(core, "incus_version_supported", return_value=True), \
                patch.object(core, "first_wave_suite", return_value="noble"), \
                patch.object(core, "missing_host_packages", return_value=[]):
            self.assertFalse(core.host_prep_needed())
        with patch.object(core, "host_prep_journal", return_value={"status": "STARTED"}), \
                patch.object(core.pwd, "getpwnam", return_value=Mock()):
            self.assertTrue(core.host_prep_needed())

    def test_install_plan_hides_unsupported_distribution_candidate(self):
        plan = {
            "os_id": "ubuntu", "os_version": "24.04", "nanny": True,
            "missing_packages": [], "incus_action": "install", "incus_current": "",
            "incus_candidate": "6.0.0-1ubuntu0.3",
            "storage": {"driver": "btrfs", "source": "/var/lib/incus/storage-pools/default",
                        "reason": "btrfs", "free": 8 << 30},
            "create_service_user": True, "host_prep_sha256": "a" * 64, "blockers": [],
            "apparmor_unix_features": "unchanged",
        }
        out = StringIO()
        with patch.object(core.sys, "stdout", out):
            core.print_host_prep_plan(plan)
        text = out.getvalue()
        self.assertIn("incus_candidate=(selected at apply from signed Zabbly stable)", text)
        self.assertNotIn("6.0.0-1ubuntu0.3", text)
        self.assertNotIn("apparmor_unix_features=kernel", text)
        plan["apparmor_unix_features"] = "kernel"
        debian = StringIO()
        with patch.object(core.sys, "stdout", debian):
            core.print_host_prep_plan(plan)
        self.assertIn("apparmor_unix_features=kernel", debian.getvalue())
        self.assertIn("AppArmor stays enabled", debian.getvalue())

    def test_btrfs_source_removes_empty_leftover_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "default"
            source.mkdir()
            core.prepare_storage_source({"driver": "btrfs", "source": str(source)})
            self.assertFalse(source.exists())
            occupied = Path(folder) / "occupied"
            occupied.mkdir()
            (occupied / "keep").write_text("data", encoding="utf-8")
            with self.assertRaises(core.InstallError):
                core.prepare_storage_source({"driver": "btrfs", "source": str(occupied)})
            directory = Path(folder) / "dir-pool"
            core.prepare_storage_source({"driver": "dir", "source": str(directory)})
            self.assertTrue(directory.is_dir())

    def test_ipv4_select_enlarges_fresh_private_bridge_when_disjoint(self):
        self.assertEqual(core.ipv4_select("10.12.0.1/24", []), "10.12.0.1/21")
        self.assertEqual(
            core.ipv4_select("192.168.0.1/24", ["192.168.4.0/24", "10.0.0.0/8"]),
            "192.168.0.1/24")
        with self.assertRaises(core.InstallError):
            core.ipv4_select("8.8.8.1/24", [])

    def test_debian_parser_pin_without_af_unix_is_a_unix_compile_mismatch(self):
        debian_conf = "policy-features=/usr/share/apparmor-features/features\n"
        debian_features = "network_v8 {af_mask {unix inet inet6\n} }\n"
        kernel_features = "network {af_unix yes}\n"
        self.assertTrue(core.apparmor_unix_compile_mismatch(
            debian_conf, debian_features, "yes"))
        self.assertFalse(core.apparmor_unix_compile_mismatch(
            debian_conf, kernel_features, "yes"))
        self.assertFalse(core.apparmor_unix_compile_mismatch(
            "#policy-features=/usr/share/apparmor-features/features\n",
            debian_features, "yes"))
        self.assertEqual(core.planned_apparmor_unix_features("bookworm", False), "kernel")
        self.assertEqual(core.planned_apparmor_unix_features("noble", False), "unchanged")
        self.assertEqual(core.planned_apparmor_unix_features("noble", True), "kernel")

    def test_ensure_apparmor_unix_features_comments_debian_pin(self):
        with tempfile.TemporaryDirectory() as folder:
            conf = Path(folder) / "parser.conf"
            conf.write_text("quiet\npolicy-features=/usr/share/apparmor-features/features\n",
                            encoding="utf-8")
            with patch.object(core, "APPARMOR_PARSER_CONF", str(conf)), \
                    patch.object(core, "apparmor_unix_compile_mismatch", return_value=True), \
                    patch.object(core, "systemd_available", return_value=False):
                self.assertTrue(core.ensure_apparmor_unix_features())
            text = conf.read_text(encoding="utf-8")
            self.assertIn("#policy-features=/usr/share/apparmor-features/features", text)
            self.assertNotRegex(text, r"(?m)^policy-features=/usr/share/apparmor-features/features$")
            self.assertIn("keeps AppArmor enabled", text)
            with patch.object(core, "APPARMOR_PARSER_CONF", str(conf)), \
                    patch.object(core, "apparmor_unix_compile_mismatch", return_value=False):
                self.assertFalse(core.ensure_apparmor_unix_features())

    def test_noninteractive_host_prep_apply_continues_to_controller_plan(self):
        args = SimpleNamespace(upgrade_status=False, upgrade_resume=False, upgrade=False,
                               downgrade=False, apply=True, confirm_host_prep_sha256="a" * 64,
                               plan=False)
        plan = {"blockers": [], "host_prep_sha256": "a" * 64}
        with patch.object(core, "existing_controller_present", return_value=False), \
                patch.object(core, "host_prep_needed", return_value=True), \
                patch.object(core, "build_host_prep_plan", return_value=plan), \
                patch.object(core, "print_host_prep_plan"), \
                patch.object(core, "apply_host_prep"):
            self.assertFalse(core.maybe_prepare_host(args, guided=False))
        self.assertFalse(args.apply)
        self.assertTrue(args.plan)
        self.assertTrue(args.host_prep_continued)


class UninstallHelpTests(unittest.TestCase):
    def test_help_hides_retired_selectors(self):
        import uninstall_core as uninstall
        out = StringIO()
        with patch.object(uninstall.sys, "stdout", out), self.assertRaises(SystemExit) as raised:
            uninstall.main(["--help"])
        self.assertEqual(raised.exception.code, 0)
        help_text = out.getvalue()
        self.assertNotIn("--apply", help_text)
        self.assertNotRegex(help_text, r"(^|\s)--scope(\s|,|$)")
        self.assertNotIn("--guided-full-plan", help_text)
        self.assertIn("--scoped", help_text)


if __name__ == "__main__":
    unittest.main()
