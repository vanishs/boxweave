"""Fresh and forward-upgrade wrapper contract tests (no host mutations)."""
import io
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import sys
import stat
from types import SimpleNamespace
from contextlib import contextmanager, nullcontext, redirect_stdout
import subprocess
from unittest.mock import patch, Mock

SOURCE = Path(__file__).resolve().parents[1] / "install.sh"
import install_core

NS = vars(install_core)
ERR = NS["InstallError"]
SHA, OLD, PREV = "a"*64, "b"*64, "c"*64

class FreshInstallerTests(unittest.TestCase):
    def test_host_confirmation_and_upgrade_transaction_are_separate_domains(self):
        machine = "1234567890abcdef"*2
        with patch("pathlib.Path.read_text", return_value=machine+"\n"):
            self.assertEqual(NS["current_host_digest"](), hashlib.sha256(machine.encode()).hexdigest())
            self.assertEqual(NS["current_host_digest"]("boxweave-native-host-v1|"),
                             hashlib.sha256(("boxweave-native-host-v1|"+machine).encode()).hexdigest())

    def test_inherited_dropin_preflight_is_advisory_and_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            generic = root / "service.d"
            generic.mkdir()
            hint = NS["inherited_service_dropin_hint"]
            self.assertEqual(hint([generic, root / "absent"]), "NO_GLOBAL_HINT_NOT_EFFECTIVE_PROOF")
            policy = generic / "zzz-lxc-service.conf"
            policy.write_bytes(b"[Service]\nNoNewPrivileges=no\n")
            before = policy.read_bytes()
            self.assertEqual(hint([generic]), "POTENTIAL_INHERITED_SERVICE_DROPIN")
            self.assertEqual(policy.read_bytes(), before)
            self.assertEqual(hint([policy]), "INHERITED_SERVICE_DROPIN_UNVERIFIED")

    def test_known_lxc_hint_is_exact_and_unknown_additions_are_not_recognized(self):
        with tempfile.TemporaryDirectory() as folder:
            policy = Path(folder) / "zzz-lxc-service.conf"
            content = b"[Service]\nNoNewPrivileges=no\n"
            policy.write_bytes(content)
            hint = NS["inherited_service_dropin_hint"]
            with patch.dict(NS, {"KNOWN_LXC_POLICY_PATH": policy,
                                 "KNOWN_LXC_POLICY_SHA": NS["digest"](content)}):
                self.assertEqual(hint([policy.parent]), "KNOWN_LXC255_POLICY_BYTES_REVIEW_REQUIRED")
                extra = policy.with_name("extra.conf")
                extra.write_text("[Service]\n")
                self.assertEqual(hint([policy.parent]), "POTENTIAL_INHERITED_SERVICE_DROPIN")
                extra.unlink()
                policy.write_bytes(content+b"# changed\n")
                self.assertEqual(hint([policy.parent]), "POTENTIAL_INHERITED_SERVICE_DROPIN")
                policy.unlink()
                other = policy.with_name("other")
                other.write_bytes(content)
                policy.symlink_to(other)
                self.assertEqual(hint([policy.parent]), "POTENTIAL_INHERITED_SERVICE_DROPIN")
                self.assertEqual(other.read_bytes(), content)

    def test_known_lxc_preflight_distinguishes_scoped_and_legacy_without_approval(self):
        from contextlib import redirect_stdout
        from io import StringIO
        with patch.dict(NS, {"inherited_service_dropin_hint": lambda: "KNOWN_LXC255_POLICY_BYTES_REVIEW_REQUIRED"}):
            out = StringIO()
            with redirect_stdout(out):
                NS["print_lifecycle_preflight"](scoped=True)
            self.assertIn("reviewed compatibility route", out.getvalue())
            self.assertIn("not a runtime-hardening or uninstall approval", out.getvalue())
            out = StringIO()
            with redirect_stdout(out):
                NS["print_lifecycle_preflight"](scoped=False)
            self.assertIn("may block verified activation (Legacy)", out.getvalue())
            self.assertNotIn("reviewed compatibility route", out.getvalue())

    def test_scoped_residue_refuses_even_dangling_links(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = tuple(Path(folder) / str(i) for i in range(5))
            with patch.dict(NS, {"SCOPED_PATHS": paths, "STATE_DIR": Path(folder) / "state"}):
                NS["refuse_scoped_existing"]()
                for path in paths:
                    path.symlink_to(path.with_name("missing"))
                    with self.assertRaisesRegex(ERR, "scoped installation evidence exists"):
                        NS["refuse_scoped_existing"]()
                    path.unlink()
                with patch.object(Path, "lstat", side_effect=PermissionError("unreadable")):
                    with self.assertRaisesRegex(ERR, "unreadable"):
                        NS["refuse_scoped_existing"]()

    def test_scoped_manifest_only_refuses_before_candidate_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            manifest = state / "install-manifest.json"
            manifest.write_text("{}")
            with patch.dict(NS, {"SCOPED_PATHS": (), "STATE_DIR": state,
                                 "private_json": Mock(return_value=({"scoped_peer_mode": "SCOPED_PEER_FRESH_V2"}, SHA))}), patch("os.geteuid", return_value=0), patch("pwd.getpwnam", return_value=Mock(pw_uid=1001)):
                with self.assertRaisesRegex(ERR, "scoped manifest"):
                    NS["refuse_scoped_existing"]()

    def test_fresh_requires_lan_candidate_before_planning(self):
        for info in (None, {"filesystem_layout": 2}, {"filesystem_layout": 2, "lan_protocol": "other"}):
            with self.subTest(info=info), patch.dict(NS, {"command_json": Mock(return_value=info)}):
                with self.assertRaises(ERR):
                    NS["require_fresh_lan_candidate"](Path("/candidate"))

    def test_apply_binds_final_default_exit_and_protected_prefix(self):
        args = SimpleNamespace(project="user-1001", lan_uplink="@default", lan_protected="10.1.0.0/16")
        resolve = Mock(side_effect=["eth0", "eth1"])
        review = Mock(side_effect=[{"ReviewSHA256": SHA}, {"ReviewSHA256": OLD}])
        with patch.dict(NS, {"current_host_digest": lambda: PREV, "reviewed_default_uplink": resolve,
                             "scoped_review": review}):
            approved = {"ReviewSHA256": SHA}
            flags = NS["recheck_lan_plan"]("/candidate", args, PREV, approved)
            self.assertEqual(flags, ["-lan-uplink", "eth0", "-lan-protected", "10.1.0.0/16"])
            review.assert_called_once_with("/candidate", args.project, flags)
            with self.assertRaisesRegex(ERR, "changed after approval"):
                NS["recheck_lan_plan"]("/candidate", args, PREV, approved)

    def test_scoped_review_binds_native_host_and_mode(self):
        machine = "0123456789abcdef" * 2
        native_host = NS["digest"](("boxweave-native-host-v1|" + machine).encode())
        review = dict(Mode="SCOPED_PEER_FRESH_V2", Project="user-1001",
                      HostSHA256=native_host, ReviewSHA256=SHA,
                      GuardSHA256=OLD, NativeSHA256=PREV)
        with patch.object(Path, "read_text", return_value=machine), patch.dict(NS, {"command_json": Mock(return_value=review)}):
            self.assertEqual(NS["scoped_review"](Path("/candidate"), "user-1001"), review)
            for key, val in (("Mode", "legacy"), ("Project", "user-9999"),
                             ("HostSHA256", SHA), ("ReviewSHA256", "bad"),
                             ("NativeSHA256", ""), ("GuardSHA256", "")):
                with self.subTest(key=key):
                    NS["command_json"].return_value = dict(review, **{key: val})
                    with self.assertRaisesRegex(ERR, "mismatch"):
                        NS["scoped_review"](Path("/candidate"), "user-1001")

    def test_scoped_plan_calls_native_readonly_before_apply(self):
        review = dict(ReviewSHA256=SHA)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "candidate"
            path.write_bytes(b"test fixture")
            binary_sha = NS["digest"](path.read_bytes())
            argv = ["install.sh", "--plan", "--scoped-peer-fresh",
                    "--local-binary", str(path), "--sha256", binary_sha]
            reader = Mock(return_value=review)
            with patch.object(sys, "argv", argv), patch("os.geteuid", return_value=0), patch("pwd.getpwnam", return_value=Mock(pw_uid=1001)), patch.dict(NS, {
                "STATE_DIR": Path(folder) / "unused-state",
                "INSTALLED_BINARY": Path(folder) / "unused-binary",
                "INSTALLED_UNIT": Path(folder) / "unused-unit",
                "FORWARD_RECEIPT": Path(folder) / "unused-fence",
                "FORWARD_STAGED": Path(folder) / "unused-candidate",
                "DOWNGRADE_COORDINATOR": Path(folder) / "unused-source",
                "refuse_scoped_existing": Mock(),
                "current_host_digest": Mock(return_value=OLD),
                "scoped_review": reader,
                "require_layout_v2": Mock(),
                "command_json": Mock(return_value={"filesystem_layout": 2, "lan_protocol": "scoped-lan-v1"}),
                "host_prep_needed": Mock(return_value=False),
                "maybe_prepare_host": Mock(return_value=False),
                "maybe_default_lan_uplink": Mock(),
            }), patch("subprocess.run") as run, patch("sys.stdout", new_callable=io.StringIO) as out:
                NS["main"]()
                reader.assert_called_once()
                self.assertEqual(reader.call_args.args[1], "user-1001")
                self.assertIn("scoped_fresh_review_sha256=" + SHA, out.getvalue())
                self.assertIn("PLAN_ONLY:", out.getvalue())
                run.assert_not_called()

    def test_retirement_reader_preflight_matches_go_fixed_paths(self):
        paths = [p for p, _ in NS["RETIREMENT_READERS"]]
        self.assertEqual(paths, ["/usr/sbin/ip", "/usr/sbin/bridge", "/usr/sbin/nft", "/usr/sbin/conntrack"])
        source = (SOURCE.parent / "internal/install/local.go").read_text()
        body = source.split("func verifyRetirementExecutables()", 1)[1]
        self.assertIn(", ".join('"' + p + '"' for p in paths), body)
        good = Mock(st_uid=0, st_mode=stat.S_IFREG | 0o755)
        self.assertTrue(NS["retirement_reader_preflight"](lambda _: good))
        for bad in (Mock(st_uid=1001, st_mode=stat.S_IFREG | 0o755),
                    Mock(st_uid=0, st_mode=stat.S_IFREG | 0o775),
                    Mock(st_uid=0, st_mode=stat.S_IFREG | 0o644),
                    Mock(st_uid=0, st_mode=stat.S_IFDIR | 0o755)):
            with self.assertRaisesRegex(ERR, "INSTALL_PREREQUISITE_UNVERIFIED"):
                NS["retirement_reader_preflight"](lambda _: bad)
        def missing(path):
            if path.endswith(("conntrack", "nft")):
                raise FileNotFoundError(path)
            return good
        with self.assertRaisesRegex(ERR, "INSTALL_MISSING_PREREQUISITE.*nftables.*conntrack"):
            NS["retirement_reader_preflight"](missing)
        with self.assertRaisesRegex(ERR, "INSTALL_PREREQUISITE_UNVERIFIED"):
            NS["retirement_reader_preflight"](Mock(side_effect=PermissionError()))

    def test_private_metadata_rejects_symlink_and_bad_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"receipt.json"
            p.write_text("{}")
            p.chmod(0o600)
            self.assertEqual(NS["private_json"](p, p.stat().st_uid)[0], {})
            link = p.with_name("link")
            link.symlink_to(p)
            with self.assertRaises(OSError):
                NS["private_json"](link, p.stat().st_uid)
            p.chmod(0o644)
            with self.assertRaises(ERR):
                NS["private_json"](p, p.stat().st_uid)

class UpgradeInstallerTests(unittest.TestCase):
    def test_exact_171_lan_route(self):
        old = dict(build=dict(version="1.7.1", state_schema=10,
                              commit="05448a92d4e7e9566dc49215b4142c944ef205e5"))
        new = dict(build=dict(lan_protocol="scoped-lan-v1"))
        for direction, source, target in (("FORWARD", old, new), ("DOWNGRADE", new, old)):
            review = dict(source=source, target=target, transition=direction,
                          lan_sha256=SHA, lan_migration=dict(Digest=SHA))
            NS["require_lan_maintenance"](review)
            for invalid in (dict(review, lan_migration=None), dict(review, lan_sha256=OLD),
                            dict(review, source=target, target=source), dict(review, source=old, target=old)):
                with self.assertRaises(ERR):
                    NS["require_lan_maintenance"](invalid)

    def args(self, **overrides):
        return SimpleNamespace(**dict(dict(fresh=False, upgrade=False, scoped_peer_fresh=False,
                                          scoped_fresh_review_sha256=None, upgrade_review_sha256=None,
                                          project="user-1001", local_binary="/candidate", apply=False,
                                          confirm_host_sha256=None, service_user="boxweave",
                                          upgrade_status=False), **overrides))

    def identities(self):
        manifest = dict(binary_sha256=OLD, version="1.0.0", build_commit="1"*40, state_schema=10, forward_baseline=NS["CURRENT_FORWARD_BASELINE"])
        target = dict(sha256=SHA, build=dict(version="1.1.0", commit="2"*40, lan_protocol="scoped-lan-v1",
                      forward_baseline=NS["CURRENT_FORWARD_BASELINE"], state_schema=10, filesystem_layout=2))
        review = dict(schema=1, lan_sha256=SHA, baseline=NS["CURRENT_FORWARD_BASELINE"], project="user-1001",
                      ready=True, blockers=[], transition="FORWARD", review_sha256=PREV, host_sha256=PREV,
                      source=dict(sha256=OLD, build=dict(version=manifest["version"], lan_protocol="scoped-lan-v1",
                                                        commit=manifest["build_commit"], forward_baseline=NS["CURRENT_FORWARD_BASELINE"], state_schema=10)), target=target)
        return manifest, review

    def path_fixture(self, folder):
        root = Path(folder)
        return dict(STATE_DIR=root/"state", INSTALLED_BINARY=root/"bin", INSTALLED_UNIT=root/"unit",
                    FORWARD_RECEIPT=root/"receipt", FORWARD_STAGED=root/"staged",
                    DOWNGRADE_COORDINATOR=root/"downgrade-source", DOWNGRADE_HANDOFF=root/"downgrade-handoff",
                    SCOPED_PATHS=(root/"scoped",))

    def test_dispatch_clean_existing_and_ambiguous_evidence(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)):
            mode = NS["installation_mode"]
            self.assertEqual(mode(self.args()), "fresh")
            with self.assertRaisesRegex(ERR, "UPGRADE_EXISTING"):
                mode(self.args(upgrade=True))
            NS["STATE_DIR"].mkdir()
            with self.assertRaisesRegex(ERR, "incomplete"):
                mode(self.args())
            manifest = NS["STATE_DIR"]/"install-manifest.json"
            manifest.write_text("{}")
            self.assertEqual(mode(self.args()), "upgrade")
            self.assertEqual(mode(self.args(upgrade=True)), "upgrade")
            for args in (self.args(fresh=True), self.args(scoped_peer_fresh=True),
                         self.args(scoped_fresh_review_sha256=SHA)):
                with self.assertRaisesRegex(ERR, "fresh-only"):
                    mode(args)
            for key in ("FORWARD_RECEIPT", "FORWARD_STAGED", "DOWNGRADE_COORDINATOR"):
                NS[key].symlink_to(Path(folder)/"missing")
                with self.assertRaisesRegex(ERR, "FORWARD_UPGRADE_IN_PROGRESS"):
                    mode(self.args())
                NS[key].unlink()

    def test_manifest_exact_identity_and_digest(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)):
            manifest = dict(schema=2, scoped_peer_mode="SCOPED_PEER_FRESH_V2",
                            forward_baseline=NS["CURRENT_FORWARD_BASELINE"], state_schema=10, native_project="user-1001",
                            service_user="boxweave", native_socket=NS["RESTRICTED_SOCKET"],
                            binary_path=str(NS["INSTALLED_BINARY"]), state_dir=str(NS["STATE_DIR"]),
                            restart_required=False, binary_sha256=SHA)
            reader = Mock(return_value=(manifest, OLD))
            with patch.dict(NS, {"private_json": reader, "root_binary_sha": Mock(return_value=SHA)}):
                self.assertEqual(NS["compatible_manifest"](self.args(), 1001), manifest)
                for key, value in (("schema", 1), ("scoped_peer_mode", "Legacy"),
                                   ("forward_baseline", "old"), ("native_project", "user-9000"),
                                   ("restart_required", True), ("native_socket", "/foreign"),
                                   ("binary_path", "/foreign"), ("state_dir", "/foreign"),
                                   ("binary_sha256", "bad")):
                    with self.subTest(key=key):
                        reader.return_value = (dict(manifest, **{key:value}), OLD)
                        with self.assertRaisesRegex(ERR, "UNSUPPORTED_OR_INCOMPLETE"):
                            NS["compatible_manifest"](self.args(), 1001)
                reader.return_value = (manifest, OLD)
                NS["root_binary_sha"].return_value = OLD
                with self.assertRaisesRegex(ERR, "INSTALLED_BINARY_UNVERIFIED"):
                    NS["compatible_manifest"](self.args(), 1001)

    def test_maintenance_rejects_incomplete_lan_evidence(self):
        _, valid = self.identities()
        NS["require_lan_maintenance"](valid)
        for row in (None, dict(valid, source=None), dict(valid, target={"build": None}),
                    dict(valid, lan_sha256=int("1" * 64)), dict(valid, target={"build": {}})):
            with self.subTest(row=row), self.assertRaisesRegex(ERR, "LAN_PROTOCOL"):
                NS["require_lan_maintenance"](row)

    def test_upgrade_review_binds_exact_build_digest_project_and_readiness(self):
        manifest, review = self.identities()
        verify = NS["verify_upgrade_review"]
        args = self.args(local_binary=None)
        verify(review, args, manifest, SHA, "1.1.0", "2"*40)
        for key, val in (("project", "user-9999"), ("ready", False), ("blockers", ["active"]),
                         ("review_sha256", "bad"), ("transition", "DOWNGRADE"), ("baseline", "old"),
                         ("target", dict(review["target"], sha256=OLD)),
                         ("source", dict(review["source"], sha256=SHA))):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
                    verify(dict(review, **{key:val}), args, manifest, SHA, "1.1.0", "2"*40)
        for version, source in (("1.2.0", "2"*40), ("1.1.0", "3"*40)):
            with self.assertRaises(ERR):
                verify(review, args, manifest, SHA, version, source)

    def test_plan_only_never_applies_and_cleans_temp_candidate(self):
        manifest, review = self.identities()
        runner = Mock(return_value=review)
        with patch.dict(NS, {"upgrade_command": runner, "current_host_digest": Mock(return_value=OLD),
                             "upgrade_postflight": Mock()}), redirect_stdout(io.StringIO()) as out:
            NS["run_upgrade"](self.args(), b"candidate", "1.1.0", "2"*40, SHA, manifest, OLD, False)
            runner.assert_called_once()
            self.assertEqual(runner.call_args.args[2], "upgrade-plan")
            self.assertFalse(runner.call_args.args[0].exists())
            NS["upgrade_postflight"].assert_not_called()
            self.assertIn("PLAN_ONLY:", out.getvalue())

    def test_apply_exact_approval_and_candidate_only(self):
        manifest, review = self.identities()
        receipt = dict(phase="COMPLETE", review=review)
        runner = Mock(side_effect=[review, receipt])
        post = Mock()
        args = self.args(apply=True, confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        with patch.dict(NS, {"upgrade_command": runner, "current_host_digest": Mock(return_value=OLD),
                             "root_binary_sha": Mock(return_value=SHA), "upgrade_postflight": post}), redirect_stdout(io.StringIO()):
            NS["run_upgrade"](args, b"candidate", "1.1.0", "2"*40, SHA, manifest, OLD, False)
            self.assertEqual([c.args[2] for c in runner.call_args_list], ["upgrade-plan", "upgrade-apply"])
            self.assertEqual(runner.call_args.args[-3:], ("-upgrade-review-sha256", PREV, "-approve-local"))
            post.assert_called_once_with(args, receipt, review)

    def test_stale_approval_or_host_or_candidate_refuses_without_apply(self):
        manifest, review = self.identities()
        for args, host, candidate in (
            (self.args(apply=True, confirm_host_sha256=OLD, upgrade_review_sha256=SHA), OLD, SHA),
            (self.args(apply=True, confirm_host_sha256=OLD, upgrade_review_sha256=PREV), SHA, SHA),
            (self.args(apply=True, confirm_host_sha256=OLD, upgrade_review_sha256=PREV), OLD, OLD),
        ):
            runner = Mock(return_value=review)
            with patch.dict(NS, {"upgrade_command": runner, "current_host_digest": Mock(return_value=host),
                                 "root_binary_sha": Mock(return_value=candidate)}), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ERR, "REVIEW_CHANGED_OR_BLOCKED"):
                    NS["run_upgrade"](args, b"candidate", "1.1.0", "2"*40, SHA, manifest, OLD, False)
                runner.assert_called_once()

    def test_interactive_decline_or_missing_terminal_refuses(self):
        manifest, review = self.identities()
        for missing in (False, True):
            runner = Mock(return_value=review)
            terminal = Mock(side_effect=OSError("no tty") if missing else [io.StringIO("NO\n"), io.StringIO()])
            with patch.dict(NS, {"upgrade_command": runner, "open": terminal}), redirect_stdout(io.StringIO()):
                with self.assertRaises((ERR, OSError)):
                    NS["run_upgrade"](self.args(), b"candidate", "1.1.0", "2"*40, SHA, manifest, OLD, True)
                runner.assert_called_once()

    def test_blocked_coordinator_json_and_exit_are_preserved(self):
        p = subprocess.CompletedProcess([], 1, stdout='{"ready":false,"blockers":["ACTIVE"]}')
        with patch("subprocess.run", return_value=p), redirect_stdout(io.StringIO()) as out:
            with self.assertRaisesRegex(ERR, "COMMAND_REFUSED"):
                NS["upgrade_command"](Path("/candidate"), self.args(), "upgrade-plan")
            self.assertIn('"ACTIVE"', out.getvalue())

    def historical_review(self):
        manifest, review = self.identities()
        return manifest, dict(review, ready=False, blockers=[NS["HISTORICAL_PREPARATION"]],
                              pending_originals=0)

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_historical_plan_and_noninteractive_apply_never_pause(self):
        manifest, review = self.historical_review()
        for args in (self.args(), self.args(apply=True, confirm_host_sha256=OLD, upgrade_review_sha256=PREV)):
            runner = Mock(return_value=review)
            with patch.dict(NS, {"upgrade_command": runner, "run_historical_preparation": Mock()}), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ERR, NS["HISTORICAL_PREPARATION"]):
                    NS["run_upgrade"](args, b"candidate", "1.1.0", "2"*40, SHA, manifest, OLD, False)
                NS["run_historical_preparation"].assert_not_called()
                runner.assert_called_once()

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_historical_blocker_requires_exact_scope_and_idle_ledger(self):
        manifest, review = self.historical_review()
        verify = NS["verify_upgrade_review"]
        verify(review, self.args(), manifest, SHA, "1.1.0", "2"*40, preparation=True)
        for changed in (dict(pending_originals=1), dict(retained_update_id="a"*32),
                        dict(blockers=[NS["HISTORICAL_PREPARATION"], "OTHER"]),
                        dict(ready=True), dict(project="user-9999"), dict(transition="EXACT_NOOP")):
            with self.assertRaises(ERR):
                verify(dict(review, **changed), self.args(), manifest, SHA, "1.1.0", "2"*40, preparation=True)

    def test_historical_cold_review_has_only_absent_released_defaults(self):
        verify = NS["verify_preparation_review"]
        row = dict(key="backups.compression_algorithm", present=False, actual="", expected="zstd", repairable=True)
        review = dict(project="user-1001", state="DRIFT", repairable=True, review_sha256=PREV, settings=[row])
        verify(review, self.args())
        for settings in ([dict(row, present=True)], [dict(row, key="restricted.devices.gpu", expected="allow")],
                         [dict(row, expected="gzip")], [row, row], []):
            with self.assertRaisesRegex(ERR, "PREPARATION_REVIEW"):
                verify(dict(review, settings=settings), self.args())

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_historical_guidance_requires_separate_approval_and_fresh_forward_review(self):
        manifest, review = self.historical_review()
        _, ready = self.identities()
        receipt = dict(phase="COMPLETE", review=ready)
        runner = Mock(side_effect=[review, ready, receipt])
        prepare = Mock()
        post = Mock()
        with patch.dict(NS, {"upgrade_command": runner, "run_historical_preparation": prepare,
                             "confirm_terminal": Mock(), "current_host_digest": Mock(return_value=OLD),
                             "root_binary_sha": Mock(return_value=SHA), "upgrade_postflight": post}), redirect_stdout(io.StringIO()):
            NS["run_upgrade"](self.args(), b"candidate", "1.1.0", "2"*40, SHA, manifest, OLD, True)
            prepare.assert_called_once()
            self.assertEqual([c.args[2] for c in runner.call_args_list], ["upgrade-plan", "upgrade-plan", "upgrade-apply"])
            NS["confirm_terminal"].assert_called_once_with("UPGRADE user-1001 TO 1.1.0", "to approve this exact plan")
            post.assert_called_once_with(self.args(), receipt, ready)

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_historical_pause_and_apply_refuse_without_separate_approval(self):
        manifest, review = self.historical_review()
        args = self.args()
        candidate = Path("/candidate")
        common = ("-source-binary", str(candidate), "-expect-sha256", SHA)
        cold = dict(project=args.project, state="DRIFT", repairable=True, review_sha256=PREV,
                    settings=[dict(key="backups.compression_algorithm", present=False, actual="", expected="zstd", repairable=True)])
        for decline in (0, 1):
            terminal = Mock(side_effect=[ERR("declined")] if decline == 0 else [None, ERR("declined")])
            command = Mock(return_value=cold)
            with patch.dict(NS, {"confirm_terminal": terminal, "upgrade_command": Mock(return_value=review),
                                 "maintenance_command": command, "current_host_digest": Mock(return_value=OLD),
                                 "maintenance_service_lock": nullcontext,
                                 "root_binary_sha": Mock(side_effect=[SHA, OLD])}), patch("subprocess.run") as run, redirect_stdout(io.StringIO()):
                with self.assertRaises(ERR):
                    NS["run_historical_preparation"](args, candidate, common, review, SHA, "1.1.0", "2"*40, manifest, OLD)
                if decline == 0:
                    run.assert_not_called()
                    command.assert_not_called()
                else:
                    run.assert_called_once_with(["systemctl", "stop", "boxweave.service"], check=True, timeout=120)
                    command.assert_called_once()
                    self.assertEqual(command.call_args.args[0][-1], "--plan")

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_historical_transitions_share_lock_and_recheck_before_restart(self):
        manifest, review = self.historical_review()
        args = self.args()
        candidate = Path("/candidate")
        common = ("-source-binary", str(candidate), "-expect-sha256", SHA)
        cold = dict(project=args.project, state="DRIFT", repairable=True, review_sha256=PREV,
                    settings=[dict(key="backups.compression_algorithm", present=False, actual="", expected="zstd", repairable=True)])
        match = dict(project=args.project, state="MATCH", repairable=False)
        for changed in (False, True):
            held = False
            transitions = []

            @contextmanager
            def lock():
                nonlocal held
                self.assertFalse(held)
                held = True
                try:
                    yield
                finally:
                    held = False

            def online(*a, **kw):
                self.assertTrue(held)
                return review

            def command(argv):
                if "--apply" in argv:
                    self.assertFalse(held)
                    return match
                if held:
                    return cold if changed else match
                return cold

            def service(argv, **kw):
                self.assertTrue(held)
                transitions.append(argv[1])

            with patch.dict(NS, {"maintenance_service_lock": lock, "confirm_terminal": Mock(),
                                 "upgrade_command": online, "maintenance_command": command,
                                 "path_present": Mock(return_value=False), "current_host_digest": Mock(return_value=OLD),
                                 "root_binary_sha": lambda path: OLD if path == NS["INSTALLED_BINARY"] else SHA}), patch("subprocess.run", side_effect=service), redirect_stdout(io.StringIO()):
                if changed:
                    with self.assertRaisesRegex(ERR, "INTERRUPTED_OR_REFUSED"):
                        NS["run_historical_preparation"](args, candidate, common, review, SHA, "1.1.0", "2"*40, manifest, OLD)
                    self.assertEqual(transitions, ["stop"])
                else:
                    NS["run_historical_preparation"](args, candidate, common, review, SHA, "1.1.0", "2"*40, manifest, OLD)
                    self.assertEqual(transitions, ["stop", "start"])
                self.assertFalse(held)

    def test_historical_busy_lock_refuses_before_service_effect(self):
        manifest, review = self.historical_review()
        args = self.args()
        with patch.dict(NS, {"maintenance_service_lock": Mock(side_effect=ERR("UPGRADE_LOCAL_MAINTENANCE_LOCK_BUSY")),
                             "confirm_terminal": Mock(), "upgrade_command": Mock(), "maintenance_command": Mock()}), patch("subprocess.run") as run, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ERR, "MAINTENANCE_LOCK_BUSY"):
                NS["run_historical_preparation"](args, Path("/candidate"), (), review, SHA, "1.1.0", "2"*40, manifest, OLD)
            run.assert_not_called()
            NS["upgrade_command"].assert_not_called()
            NS["maintenance_command"].assert_not_called()

    def test_original_status_never_downloads_or_mutates(self):
        runner = Mock(return_value=dict(phase="IDLE"))
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)), patch.dict(NS, {
                "upgrade_command": runner, "root_binary_sha": Mock(return_value=OLD)}), redirect_stdout(io.StringIO()):
            NS["original_upgrade"](self.args(upgrade_status=True), OLD)
            runner.assert_called_once()
            self.assertEqual(runner.call_args.args[2], "upgrade-status")

    def admission_wire(self, original, body=None):
        review = original["review"]
        if body is None:
            body = json.dumps(original).encode()
        source, target = review["source"]["sha256"], review["target"]["sha256"]
        return dict(admission=dict(version=1, lineage=review["baseline"], phase=original["phase"],
            host_sha256=review["host_sha256"], project=review["project"], review_sha256=review["review_sha256"],
            source_sha256=source, target_sha256=target,
            coordinator_sha256=source if review["transition"] == "DOWNGRADE" else target,
            target_manifest_sha256=PREV, target_schema=review["target"]["build"]["state_schema"],
            target_layout=review["target"]["build"]["filesystem_layout"],
            body_sha256=hashlib.sha256(body).hexdigest()), body=base64.b64encode(body).decode())

    def admission_wire_sha(self, wire):
        return hashlib.sha256((json.dumps(wire, separators=(",", ":"))+"\n").encode()).hexdigest()

    def test_admission_rejects_noncanonical_wire(self):
        _, review = self.identities()
        wire = self.admission_wire(dict(schema=2, phase="DRAINING", review=review))
        self.assertEqual(NS["decode_forward_admission"](wire, self.admission_wire_sha(wire))[0], wire["admission"])
        raw = json.dumps(wire, separators=(",", ":"))+"\n"
        for changed in (raw.replace('"version":1', '"version":1,"version":1'), json.dumps(wire)+"\n"):
            with self.assertRaisesRegex(ERR, "ADMISSION_HEADER_UNVERIFIED"):
                NS["decode_forward_admission"](json.loads(changed), hashlib.sha256(changed.encode()).hexdigest())

    def test_resume_exact_staged_original_and_refuses_missing_or_changed_candidate(self):
        _, review = self.identities()
        args = self.args(confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        original = dict(schema=2, phase="DRAINING", review=review)
        result = dict(schema=2, phase="COMPLETE", review=review)
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)):
            runner = Mock(side_effect=[original, result])
            post = Mock()
            # A future body format is deliberately opaque to the wrapper.
            wire = self.admission_wire(original, b'{"future":true}')
            with patch.dict(NS, {"private_json": Mock(return_value=(wire, self.admission_wire_sha(wire))),
                                 "current_host_digest": lambda domain="": PREV if domain else OLD,
                                 "upgrade_command": runner, "root_binary_sha": Mock(side_effect=[OLD, SHA, SHA]),
                                 "upgrade_postflight": post}), redirect_stdout(io.StringIO()):
                NS["FORWARD_RECEIPT"].touch()
                NS["FORWARD_STAGED"].touch()
                NS["original_upgrade"](args, OLD)
                self.assertEqual([c.args[0] for c in runner.call_args_list], [NS["FORWARD_STAGED"]]*2)
                self.assertEqual(runner.call_args.args[2:], ("upgrade-resume", "-upgrade-review-sha256", PREV, "-approve-local"))
                post.assert_called_once_with(args, result, review)
            for staged, digest in ((False, OLD), (True, OLD)):
                if staged:
                    NS["FORWARD_STAGED"].touch()
                else:
                    NS["FORWARD_STAGED"].unlink()
                runner = Mock(return_value=original)
                with patch.dict(NS, {"private_json": Mock(return_value=(wire, self.admission_wire_sha(wire))),
                                 "current_host_digest": lambda domain="": PREV if domain else OLD, "upgrade_command": runner,
                                     "root_binary_sha": Mock(side_effect=[OLD,digest])}), redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ERR, "CANDIDATE_MISSING|STAGED_CANDIDATE_UNVERIFIED"):
                        NS["original_upgrade"](args, OLD)
                    runner.assert_not_called()
            NS["FORWARD_RECEIPT"].unlink()
            with patch.dict(NS, {"root_binary_sha": Mock(return_value=OLD),
                                 "upgrade_command": Mock()}), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ERR, "ORPHAN_STAGE"):
                    NS["original_upgrade"](args, OLD)
                NS["upgrade_command"].assert_not_called()

    def test_original_host_domain_mismatch_refuses_before_observer(self):
        _, review = self.identities()
        original = dict(schema=2, phase="DRAINING", review=review)
        wire = self.admission_wire(original)
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)):
            NS["FORWARD_RECEIPT"].touch()
            NS["FORWARD_STAGED"].touch()
            runner = Mock()
            with patch.dict(NS, {"private_json": Mock(return_value=(wire, self.admission_wire_sha(wire))),
                                 "root_binary_sha": Mock(return_value=OLD),
                                 "current_host_digest": Mock(return_value=OLD),
                                 "upgrade_command": runner}), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ERR, "EXACT_ORIGINAL_REVIEW_REQUIRED"):
                    NS["original_upgrade"](self.args(upgrade_status=True), OLD)
                runner.assert_not_called()

    def test_admission_header_tamper_refuses_before_observer(self):
        _, review = self.identities()
        original = dict(schema=2, phase="DRAINING", review=review)
        wire = self.admission_wire(original)
        for value in (original, dict(wire, body="bad"), dict(wire, admission=dict(wire["admission"], version=2)),
                      dict(wire, admission=dict(wire["admission"], coordinator_sha256="d"*64))):
            with self.assertRaisesRegex(ERR, "ADMISSION_HEADER_UNVERIFIED"):
                NS["decode_forward_admission"](value)

    def migration_identities(self):
        manifest, review = self.identities()
        review["schema"] = 2
        review["schema_route"] = [{
            "from": 8, "to": 9, "id": "schema-8-to-9-box-labels-v1",
            "source_fingerprint": "733d917c7bdb9a71ba101872c78dc84da9b2f39c2b603b4a57c2dd746780bb4e",
            "target_fingerprint": "bdac465dc92d453378ca590fcce1a7275f39d1b78dd4faa2cc7befcd910db735",
        }]
        review["pending_originals"] = 0
        review["target"]["build"].update(forward_baseline="scoped-v2-forward-v3", state_schema=9)
        return manifest, review

    def test_retained_local_review_with_and_without_project_evolution(self):
        manifest, review = self.identities()
        args = self.args()
        first = dict(id="a"*32, sha256="1"*64)
        second = dict(id="b"*32, sha256="2"*64)
        review.update(pending_originals=2, retained_local=[first, second])
        verify = NS["verify_upgrade_review"]
        verify(review, args, manifest, SHA, "1.1.0", "2"*40)
        for changed in (
                dict(pending_originals=1), dict(pending_originals=True),
                dict(retained_local=[second, first]), dict(retained_local=[first, first]),
                dict(retained_local=[dict(first, sha256="bad"), second]),
                dict(retained_create_id="c"*32), dict(persistent_blockers=[{"domain":"operations","count":1}]),
                dict(transition="EXACT_NOOP"), dict(schema=2),
                dict(schema_route=[{"from":8,"to":9}])):
            with self.subTest(changed=changed), self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
                verify(dict(review, **changed), args, manifest, SHA, "1.1.0", "2"*40)
        evolution = dict(source_sha256="1"*64, target_sha256="2"*64,
                         changes=[dict(key="restricted.containers.interception",
                                       actual="", expected="allow", present=False)])
        evolved = dict(review, schema=2, project_evolution=evolution)
        verify(evolved, args, manifest, SHA, "1.1.0", "2"*40)
        with self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
            verify(dict(evolved, schema=1), args, manifest, SHA, "1.1.0", "2"*40)

    def test_retained_local_status_and_resume_use_exact_staged_target(self):
        _, review = self.identities()
        review.update(pending_originals=1, retained_local=[dict(id="a"*32, sha256="b"*64)])
        original = dict(schema=2, phase="DRAINING", review=review)
        complete = dict(schema=2, phase="COMPLETE", review=review)
        args = self.args(confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)):
            NS["FORWARD_RECEIPT"].touch()
            NS["FORWARD_STAGED"].touch()
            runner = Mock(side_effect=[original, complete])
            wire = self.admission_wire(original)
            with patch.dict(NS, {"private_json": Mock(return_value=(wire, self.admission_wire_sha(wire))),
                                 "current_host_digest": lambda domain="": PREV if domain else OLD,
                                "root_binary_sha": Mock(side_effect=[OLD, SHA, SHA]),
                                "upgrade_command": runner,
                                "upgrade_postflight": Mock()}), redirect_stdout(io.StringIO()):
                NS["original_upgrade"](args, OLD)
                self.assertEqual([c.args[0] for c in runner.call_args_list], [NS["FORWARD_STAGED"]]*2)
                self.assertEqual([c.args[2] for c in runner.call_args_list], ["upgrade-status", "upgrade-resume"])
            changed = dict(original, review=dict(review, review_sha256="d"*64))
            runner = Mock(return_value=changed)
            with patch.dict(NS, {"private_json": Mock(return_value=(wire, self.admission_wire_sha(wire))),
                                 "current_host_digest": lambda domain="": PREV if domain else OLD,
                                "root_binary_sha": Mock(side_effect=[OLD,SHA]),
                                "upgrade_command": runner}), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ERR, "ORIGINAL_RECEIPT_CHANGED"):
                    NS["original_upgrade"](args, OLD)
                runner.assert_called_once()
            runner = Mock()
            with patch.dict(NS, {"private_json": Mock(return_value=(wire, self.admission_wire_sha(wire))),
                                 "current_host_digest": lambda domain="": PREV if domain else OLD,
                                "root_binary_sha": Mock(side_effect=[OLD,OLD]),
                                "upgrade_command": runner}), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ERR, "STAGED_CANDIDATE_UNVERIFIED"):
                    NS["original_upgrade"](args, OLD)
                runner.assert_not_called()

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_product_schema_migration_retained_set(self):
        manifest, review = self.identities()
        target = (NS["CURRENT_FORWARD_BASELINE"], 9)
        source = (NS["FORWARD_BASELINE"], 8)
        review["target"]["build"].update(forward_baseline=target[0], state_schema=9)
        first = dict(id="a"*32, sha256="1"*64, ledger_sha256="3"*64)
        second = dict(id="b"*32, sha256="2"*64, ledger_sha256="4"*64)
        review.update(schema=2, schema_route=NS["FORWARD_SCHEMA_ROUTES"][(source, target)],
                      pending_originals=2, retained_local=[first, second])
        verify = NS["verify_upgrade_review"]
        verify(review, self.args(), manifest, SHA, "1.1.0", "2"*40)
        for changed in (dict(retained_local=[dict(id=first["id"],sha256=first["sha256"]), second]),
                        dict(retained_local=[dict(first,ledger_sha256="bad"), second]),
                        dict(retained_local=[second, first]),
                        dict(pending_originals=1),
                        dict(schema=1), dict(schema_route=[]),
                        dict(schema_route=[dict(review["schema_route"][0],id="foreign")])):
            with self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
                verify(dict(review, **changed), self.args(), manifest, SHA, "1.1.0", "2"*40)

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_schema_migration_review_and_exact_staged_resume(self):
        manifest, review = self.migration_identities()
        args = self.args(confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        # Test-only schema never passes the production wrapper.
        with self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
            NS["verify_upgrade_review"](review, args, manifest, SHA, "1.1.0", "2"*40)
        source = (NS["FORWARD_BASELINE"], 8)
        target = ("scoped-v2-forward-v3", 9)
        with patch.dict(NS, {"FORWARD_SCHEMA_PAIRS": {source, target},
                             "FORWARD_SCHEMA_ROUTES": {(source, target): review["schema_route"]}}):
            NS["verify_upgrade_review"](review, args, manifest, SHA, "1.1.0", "2"*40)
            for changed in ({"schema": 1}, {"schema_route": []}, {"pending_originals": 1},
                            {"retained_update_id": "a"*32}, {"baseline": "scoped-v2-forward-v3"}):
                with self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
                    NS["verify_upgrade_review"](dict(review, **changed), args, manifest, SHA, "1.1.0", "2"*40)
            original = dict(schema=3, phase="MIGRATING", review=review)
            result = dict(schema=3, phase="COMPLETE", review=review)
            with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)):
                NS["FORWARD_RECEIPT"].touch()
                NS["FORWARD_STAGED"].touch()
                runner = Mock(side_effect=[original, result])
                with patch.dict(NS, {"private_json": Mock(return_value=(original, OLD)),
                                     "root_binary_sha": Mock(side_effect=[OLD, SHA, SHA]),
                                     "current_host_digest": Mock(return_value=OLD), "upgrade_command": runner,
                                     "upgrade_postflight": Mock()}), redirect_stdout(io.StringIO()):
                    NS["original_upgrade"](args, OLD)
                    self.assertEqual([call.args[0] for call in runner.call_args_list], [NS["FORWARD_STAGED"]]*2)
                    self.assertEqual(runner.call_args_list[0].args[2], "upgrade-status")
                    self.assertEqual(runner.call_args_list[1].args[2], "upgrade-resume")
                with patch.dict(NS, {"private_json": Mock(return_value=(original, OLD)),
                                     "root_binary_sha": Mock(return_value=OLD),
                                     "upgrade_command": Mock()}), redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ERR, "STAGED_CANDIDATE_UNVERIFIED"):
                        NS["original_upgrade"](args, OLD)
                    NS["upgrade_command"].assert_not_called()

    def current_downgrade_identities(self):
        manifest, review = self.identities()
        manifest["version"] = "1.8.0-rc.2"
        review["source"]["build"]["version"] = manifest["version"]
        review["target"]["build"]["version"] = "1.8.0-rc.1"
        review["transition"] = "DOWNGRADE"
        return manifest, review

    def test_current_downgrade_exact_review_and_source_coordinator(self):
        manifest, review = self.current_downgrade_identities()
        args = self.args(downgrade=True, apply=True, confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        with self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
            NS["verify_upgrade_review"](review, self.args(), manifest, SHA, "1.8.0-rc.1", "2"*40)
        receipt = dict(phase="COMPLETE", review=review)
        runner = Mock(side_effect=[review, receipt])
        post = Mock()
        with patch.dict(NS, {"upgrade_command": runner, "current_host_digest": Mock(return_value=OLD),
                             "root_binary_sha": lambda path: OLD if path == NS["INSTALLED_BINARY"] else SHA,
                             "upgrade_postflight": post}), redirect_stdout(io.StringIO()):
            NS["run_upgrade"](args, b"candidate", "1.8.0-rc.1", "2"*40, SHA, manifest, OLD, False)
            self.assertEqual([c.args[0] for c in runner.call_args_list], [NS["INSTALLED_BINARY"]]*2)
            self.assertTrue(all("-allow-schema-downgrade" in c.args for c in runner.call_args_list))
            post.assert_called_once_with(args, receipt, review)

    def test_current_downgrade_resume_stays_fenced_and_uses_newer_coordinator(self):
        _, review = self.current_downgrade_identities()
        original = dict(schema=2, phase="STARTING", review=review)
        result = dict(schema=2, phase="COMPLETE", review=review)
        args = self.args(confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)):
            for key in ("FORWARD_RECEIPT", "FORWARD_STAGED", "DOWNGRADE_COORDINATOR"):
                NS[key].touch()
            wire = self.admission_wire(original)
            runner = Mock(side_effect=[original,result])
            with patch.dict(NS, {"private_json": Mock(return_value=(wire,self.admission_wire_sha(wire))),
                                 "current_host_digest": lambda domain="": PREV if domain else OLD,
                                 "root_binary_sha": lambda path: OLD if path == NS["DOWNGRADE_COORDINATOR"] else SHA,
                                 "upgrade_command": runner, "upgrade_postflight": Mock()}), redirect_stdout(io.StringIO()):
                NS["original_upgrade"](args, OLD)
                self.assertEqual([c.args[0] for c in runner.call_args_list], [NS["DOWNGRADE_COORDINATOR"]]*2)
                NS["DOWNGRADE_COORDINATOR"].unlink()
                with self.assertRaisesRegex(ERR, "DOWNGRADE_EXACT_SOURCE_COORDINATOR_MISSING"):
                    NS["original_upgrade"](args, OLD)

    def downgrade_identities(self):
        source = (NS["CURRENT_FORWARD_BASELINE"], 9)
        target = (NS["FORWARD_BASELINE"], 8)
        manifest = dict(binary_sha256=OLD, version="1.5.0-rc.1", build_commit="1"*40,
                        forward_baseline=source[0], state_schema=9)
        sha = "d3934380b50f9f64916730963120ff023cedc32361961f691add700e0f0cf504"
        commit = "47f383dc0ad5bd5759fca607fd9d19a06ab4d146"
        review = dict(schema=2, baseline=source[0], project="user-1001", ready=True,
                      blockers=[], transition="DOWNGRADE", review_sha256=PREV,
                      pending_originals=0, schema_route=NS["FORWARD_SCHEMA_ROUTES"][(source, target)],
                      source=dict(sha256=OLD, build=dict(version=manifest["version"],
                                  commit=manifest["build_commit"], forward_baseline=source[0],
                                  state_schema=9, artifact_host_delivery=True)),
                      target=dict(sha256=sha, build=dict(version="1.4.0", commit=commit,
                                  forward_baseline=target[0], state_schema=8, artifact_host_delivery=True)))
        return manifest, review, sha, commit

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_downgrade_requires_explicit_intent_and_exact_published_reader(self):
        manifest, review, sha, commit = self.downgrade_identities()
        verify = NS["verify_upgrade_review"]
        with patch("platform.machine", return_value="x86_64"):
            verify(review, self.args(downgrade=True), manifest, sha, "1.4.0", commit)
            with self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
                verify(review, self.args(), manifest, sha, "1.4.0", commit)
            for changed in (dict(schema_route=[]), dict(transition="FORWARD"),
                            dict(project_evolution={"changes": []}),
                            dict(target=dict(review["target"], sha256=SHA))):
                with self.subTest(changed=changed), self.assertRaisesRegex(ERR, "IDENTITY_OR_READINESS"):
                    verify(dict(review, **changed), self.args(downgrade=True), manifest, sha, "1.4.0", commit)

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_downgrade_plan_and_apply_use_exact_installed_source(self):
        manifest, review, sha, commit = self.downgrade_identities()
        receipt = dict(phase="COMPLETE", review=review)
        args = self.args(downgrade=True, apply=True, confirm_host_sha256=OLD,
                         upgrade_review_sha256=PREV)
        runner = Mock(side_effect=[review, receipt])
        post = Mock()
        with patch("platform.machine", return_value="x86_64"), patch.dict(NS, {
                "upgrade_command": runner, "current_host_digest": Mock(return_value=OLD),
                "root_binary_sha": lambda path: OLD if path == NS["INSTALLED_BINARY"] else sha,
                "upgrade_postflight": post}), redirect_stdout(io.StringIO()):
            NS["run_upgrade"](args, b"candidate", "1.4.0", commit, sha, manifest, OLD, False)
            self.assertEqual([c.args[0] for c in runner.call_args_list], [NS["INSTALLED_BINARY"]]*2)
            self.assertEqual([c.args[2] for c in runner.call_args_list], ["upgrade-plan", "upgrade-apply"])
            self.assertTrue(all("-allow-schema-downgrade" in c.args for c in runner.call_args_list))
            post.assert_called_once_with(args, receipt, review)

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_downgrade_resume_uses_preserved_source_not_installed_old_reader(self):
        _, review, sha, _ = self.downgrade_identities()
        original = dict(schema=3, phase="ACTIVATING", review=review)
        result = dict(schema=3, phase="COMPLETE", review=review)
        args = self.args(confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)), patch("platform.machine", return_value="x86_64"):
            for key in ("FORWARD_RECEIPT", "FORWARD_STAGED", "DOWNGRADE_COORDINATOR"):
                NS[key].touch()
            runner = Mock(side_effect=[original, result])
            with patch.dict(NS, {"private_json": Mock(return_value=(original, OLD)),
                                 "root_binary_sha": lambda path: OLD if path == NS["DOWNGRADE_COORDINATOR"] else sha,
                                 "current_host_digest": Mock(return_value=OLD), "upgrade_command": runner,
                                 "upgrade_postflight": Mock()}), redirect_stdout(io.StringIO()):
                NS["original_upgrade"](args, OLD)
                self.assertEqual([c.args[0] for c in runner.call_args_list], [NS["DOWNGRADE_COORDINATOR"]]*2)
                self.assertEqual([c.args[2] for c in runner.call_args_list], ["upgrade-status", "upgrade-resume"])
                NS["DOWNGRADE_COORDINATOR"].unlink()
                with self.assertRaisesRegex(ERR, "DOWNGRADE_EXACT_SOURCE_COORDINATOR_MISSING"):
                    NS["original_upgrade"](args, OLD)

    @unittest.skip("Pre-baseline release route; historical reference in v1.6.x checkout")
    def test_downgrade_post_fence_handoff_resumes_startup_with_exact_source(self):
        _, review, sha, _ = self.downgrade_identities()
        original = dict(schema=3, phase="COMPLETE", review=review)
        args = self.args(confirm_host_sha256=OLD, upgrade_review_sha256=PREV)
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)), patch("platform.machine", return_value="x86_64"):
            NS["DOWNGRADE_COORDINATOR"].touch()
            NS["DOWNGRADE_HANDOFF"].touch()
            runner = Mock(side_effect=[original, original])
            reader = Mock(return_value=(original, OLD))
            with patch.dict(NS, {"private_json": reader,
                                 "root_binary_sha": lambda path: OLD if path == NS["DOWNGRADE_COORDINATOR"] else sha,
                                 "current_host_digest": Mock(return_value=OLD), "upgrade_command": runner,
                                 "upgrade_postflight": Mock()}), redirect_stdout(io.StringIO()):
                NS["original_upgrade"](args, OLD)
                reader.assert_called_once_with(NS["DOWNGRADE_HANDOFF"], 0, mode=0o644)
                self.assertEqual([c.args[0] for c in runner.call_args_list], [NS["DOWNGRADE_COORDINATOR"]]*2)
                self.assertEqual([c.args[2] for c in runner.call_args_list], ["upgrade-status", "upgrade-resume"])
                NS["FORWARD_STAGED"].touch()
                with self.assertRaisesRegex(ERR, "DOWNGRADE_ORIGINAL_HANDOFF_UNVERIFIED"):
                    NS["original_upgrade"](args, OLD)
                NS["FORWARD_STAGED"].unlink()
                NS["DOWNGRADE_HANDOFF"].unlink()
                with self.assertRaisesRegex(ERR, "DOWNGRADE_ORIGINAL_HANDOFF_UNVERIFIED"):
                    NS["original_upgrade"](args, OLD)

    def test_postflight_requires_complete_receipt_digest_runtime_and_doctor(self):
        _, review = self.identities()
        args = self.args()
        status = dict(binary_sha256=SHA, version="1.1.0", build_commit="2"*40, native_project=args.project,
                      service_user="boxweave", forward_baseline=NS["CURRENT_FORWARD_BASELINE"], state_schema=10,
                      scoped_peer_mode="SCOPED_PEER_FRESH_V2", service_active=True, restart_required=False)
        doctor = dict(version="1.1.0", commit="2"*40, schema_version=10, ready=True, mcp_ready=True, native=dict(ready=True))
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)), patch.dict(NS, {
                "root_binary_sha": Mock(return_value=SHA), "command_json": Mock(return_value=status),
                "doctor_postflight": Mock(return_value=doctor)}), redirect_stdout(io.StringIO()) as out:
            post = NS["upgrade_postflight"]
            post(args, dict(phase="COMPLETE", review=review), review)
            self.assertIn("UPGRADE_COMPLETE", out.getvalue())
            with self.assertRaisesRegex(ERR, "PHASE_UNVERIFIED"):
                post(args, dict(phase="DRAINING", review=review), review)
            NS["doctor_postflight"].return_value = dict(doctor, ready=False)
            with self.assertRaisesRegex(ERR, "POSTFLIGHT_UNVERIFIED"):
                post(args, dict(phase="COMPLETE", review=review), review)

    def test_main_dispatch_rejects_mixed_approval_and_avoids_release_lookup_in_recovery(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)), patch.dict(NS, {
                "current_host_digest": Mock(return_value=OLD), "select_release": Mock(),
                "original_upgrade": Mock(), "compatible_manifest": Mock(), "require_layout_v2": Mock(),
                "maybe_prepare_host": Mock(return_value=False)}), patch("os.geteuid", return_value=0), patch("pwd.getpwnam", return_value=Mock(pw_uid=1001)):
            NS["STATE_DIR"].mkdir()
            (NS["STATE_DIR"]/"install-manifest.json").write_text("{}")
            for argv in (
                ["--apply", "--project", "user-1001", "--confirm-host-sha256", OLD],
                ["--apply", "--project", "user-1001", "--confirm-host-sha256", OLD,
                 "--scoped-fresh-review-sha256", SHA, "--upgrade-review-sha256", PREV],
                ["--plan", "--upgrade-review-sha256", PREV],
                ["--plan", "--public-origin", "https://example.org"],
                ["--upgrade-status", "--version", "v1.1.0"],
                ["--upgrade-resume", "--project", "user-1001", "--confirm-host-sha256", OLD],
            ):
                with patch.object(sys, "argv", ["install.sh", *argv]), self.assertRaises(ERR):
                    NS["main"]()
            with patch.object(sys, "argv", ["install.sh", "--upgrade-status"]):
                NS["main"]()
            NS["original_upgrade"].assert_called_once()
            NS["select_release"].assert_not_called()

    def test_resume_rejects_lan_flags_before_original_upgrade(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(NS, self.path_fixture(folder)), patch.dict(NS, {
                "current_host_digest": Mock(return_value=OLD), "select_release": Mock(),
                "original_upgrade": Mock(), "compatible_manifest": Mock(), "require_layout_v2": Mock(),
                "maybe_prepare_host": Mock(return_value=False)}), patch("os.geteuid", return_value=0), patch("pwd.getpwnam", return_value=Mock(pw_uid=1001)):
            NS["STATE_DIR"].mkdir()
            (NS["STATE_DIR"] / "install-manifest.json").write_text("{}")
            for argv in (
                ["--upgrade-resume", "--project", "user-1001", "--confirm-host-sha256", OLD,
                 "--upgrade-review-sha256", PREV, "--lan-uplink", "eth0"],
                ["--upgrade-status", "--lan-protected", "10.1.0.0/16"],
            ):
                with self.subTest(argv=argv), patch.object(sys, "argv", ["install.sh", *argv]), self.assertRaisesRegex(
                        ERR, "does not select a new candidate or fresh options"):
                    NS["main"]()
            NS["original_upgrade"].assert_not_called()
            NS["select_release"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
