"""Source isolation and installed fixture regression checks."""
from pathlib import Path
import os
import pwd
import subprocess
import sqlite3
import shutil
import tempfile
import unittest
from unittest.mock import patch

import schema_evolution_demo as demo
import schema_evolution_candidate as private
from schema_evolution_installed import peer_policy_history, schema_route
import schema_evolution_private_probe as probe
from schema_evolution_private_probe import (edit_private_probe, private_probe_rows,
                                            PRIVATE_PROBE_DDL, PRIVATE_PROBE_PAYLOAD)
from generate_install_wrapper import render

ROOT = Path(__file__).resolve().parents[1]


class SchemaDemoTests(unittest.TestCase):
    def test_installed_lane_has_no_historical_download_route(self):
        shell = (ROOT / "scripts/schema_evolution_installed.sh").read_text()
        self.assertIn('test "${SCHEMA_SOURCE:-}" = fresh-v10', shell)
        self.assertLess(shell.index('test "${SCHEMA_SOURCE:-}" = fresh-v10'), shell.index("mktemp"))
        self.assertNotIn("/releases/download/", shell)
        source = (ROOT / "scripts/schema_evolution_installed.py").read_text()
        self.assertIn('assert source == "fresh-v10"', source)
        self.assertNotIn("verify_legacy_refusal", source)
        self.assertNotIn("HISTORICAL_PREPARATION", source)

    def test_installed_python_syntax(self):
        for name in ("schema_evolution_installed.py", "schema_evolution_demo.py", "schema_evolution_private_probe.py"):
            compile((ROOT / "scripts" / name).read_bytes(), name, "exec")

    @unittest.skip("Pre-baseline migration fixture; reproduce at the recorded historical checkout")
    def test_overlay_uses_copy_and_does_not_change_normal_registry(self):
        paths = [
            "internal/state/schema_v9_test.go",
            "internal/state/migration_v8_v9_test.go",
            "internal/state/schema_migration_registry.go",
            "internal/state/schema_migration_pair.go",
            "internal/state/store.go",
            "internal/install/forward_upgrade_plan.go",
            "internal/install/forward_schema_protocol.go",
            "scripts/install_core.py",
            "install.sh",
        ]
        paths += [p.relative_to(ROOT).as_posix()
                  for p in (ROOT / "tests/schema_evolution").glob("*.go.demo")]
        before = {p: (ROOT / p).read_bytes() for p in paths}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for p in paths:
                dst = root / p
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / p, dst)
            demo.overlay(root)
            self.assertIn("const SchemaVersion = 9", (root / "internal/state/store.go").read_text())
            self.assertIn("exampleV8V9Pair()", (root / "internal/state/schema_migration_pair.go").read_text())
            self.assertEqual((root / "demo-install.sh").read_bytes(),
                             render((root / "scripts/install_core.py").read_bytes()))
            self.assertIn(demo.DEMO, (root / "scripts/install_core.py").read_text())
            for name in ("schema_v9", "migration_v8_v9"):
                self.assertFalse((root / "internal/state" / (name + "_test.go")).exists())
                self.assertEqual((root / "internal/state" / (name + "_demo.go")).read_bytes(),
                                 before["internal/state/" + name + "_test.go"])
            with self.assertRaises((FileNotFoundError, ValueError)):
                demo.overlay(root)
        self.assertEqual(before, {p: (ROOT / p).read_bytes() for p in paths})
        self.assertIn("const SchemaVersion = 9", (ROOT / "internal/state/store.go").read_text())
        self.assertIn("unknownV8V9Pair()", (ROOT / "internal/state/schema_migration_pair.go").read_text())

    @unittest.skipUnless(os.geteuid() == 0, "root-owned history fixture")
    def test_installed_peer_history_oracle(self):
        fixtures = ROOT / "internal" / "install" / "testdata" / "evolution_baseline_records"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, b = root / "policy-00000001.json", root / "policy-00000002.json"
            a.write_bytes((fixtures / "boot-policy-grant-v2.json").read_bytes())
            a.chmod(0o600)
            previous = peer_policy_history("user-1001", root)
            self.assertEqual(previous[0][2], "3036fd17dfcc8a45c7a89d3922394173cb9d17ce76bb966b63f00bf9e6e79eee")
            b.write_bytes((fixtures / "boot-policy-revoke-v2.json").read_bytes())
            b.chmod(0o600)
            self.assertEqual(peer_policy_history("user-1001", root)[:-1], previous)
            b.write_bytes(b.read_bytes().replace(previous[0][2].encode(), b"0" * 64))
            with self.assertRaises(AssertionError):
                peer_policy_history("user-1001", root)

    def test_private_probe_only_changes_exact_fixture_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.sqlite"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE schema_version(version INTEGER)")
                db.execute("INSERT INTO schema_version VALUES (11)")
                db.execute("CREATE TABLE owned_boxes(uuid TEXT PRIMARY KEY, project TEXT, deleted_at INTEGER)")
                db.execute("INSERT INTO owned_boxes VALUES ('owned','user-1001',0),('foreign','user-2002',0)")
                db.execute(PRIVATE_PROBE_DDL)
            with self.assertRaises(AssertionError):
                edit_private_probe(path, "user-1001", "foreign", "insert")
            edit_private_probe(path, "user-1001", "owned", "insert")
            with self.assertRaises(AssertionError):
                edit_private_probe(path, "user-1001", "owned", "insert")
            with sqlite3.connect(path) as db:
                self.assertEqual(private_probe_rows(db), [("owned", PRIVATE_PROBE_PAYLOAD)])
                db.execute("UPDATE evolution_probe SET payload=? WHERE box_uuid='owned'", (b"foreign",))
            with self.assertRaises(AssertionError):
                edit_private_probe(path, "user-1001", "owned", "remove")
            with sqlite3.connect(path) as db:
                self.assertEqual(private_probe_rows(db), [("owned", b"foreign")])
                db.execute("UPDATE evolution_probe SET payload=? WHERE box_uuid='owned'", (PRIVATE_PROBE_PAYLOAD,))
            edit_private_probe(path, "user-1001", "owned", "remove")
            with sqlite3.connect(path) as db:
                self.assertEqual(private_probe_rows(db), [])
                self.assertEqual(db.execute("SELECT uuid,project FROM owned_boxes ORDER BY uuid").fetchall(),
                                 [("foreign", "user-2002"), ("owned", "user-1001")])

    @unittest.skipUnless(os.geteuid() == 0 and shutil.which("runuser"), "requires privilege drop")
    def test_private_probe_crosses_inaccessible_checkout_as_ledger_owner(self):
        user = pwd.getpwnam("nobody")
        with tempfile.TemporaryDirectory() as checkout, tempfile.TemporaryDirectory() as state:
            script = Path(checkout) / "schema_evolution_private_probe.py"
            script.write_bytes(Path(probe.__file__).read_bytes())
            self.assertEqual(subprocess.run(["runuser", "-u", user.pw_name, "--",
                                             "test", "-r", str(script)]).returncode, 1)
            path = Path(state) / "probe.sqlite"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE schema_version(version INTEGER)")
                db.execute("INSERT INTO schema_version VALUES (11)")
                db.execute("CREATE TABLE owned_boxes(uuid TEXT PRIMARY KEY, project TEXT, deleted_at INTEGER)")
                db.execute("INSERT INTO owned_boxes VALUES ('owned','user-1001',0)")
                db.execute(PRIVATE_PROBE_DDL)
            os.chown(state, user.pw_uid, user.pw_gid)
            os.chown(path, user.pw_uid, user.pw_gid)
            path.chmod(0o600)
            inode = path.stat().st_ino
            with patch.object(probe, "__file__", str(script)):
                probe.run_private_probe_as(user.pw_name, path, "user-1001", "owned", "insert")
                with sqlite3.connect(path) as db:
                    self.assertEqual(private_probe_rows(db), [("owned", PRIVATE_PROBE_PAYLOAD)])
                probe.run_private_probe_as(user.pw_name, path, "user-1001", "owned", "remove")
            with sqlite3.connect(path) as db:
                self.assertEqual(private_probe_rows(db), [])
            self.assertEqual((path.stat().st_uid, path.stat().st_ino), (user.pw_uid, inode))
            self.assertEqual(Path(checkout).stat().st_mode & 0o777, 0o700)

    def test_private_candidate_delta_is_bounded(self):
        paths = (private.FIXTURE, private.REGISTRY, private.STORE, private.WRAPPER_CORE)
        before = {name: (ROOT / name).read_bytes() for name in paths}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, raw in before.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            private.overlay(root)
            actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
                      and (p.relative_to(root).as_posix() not in before
                           or p.read_bytes() != before[p.relative_to(root).as_posix()])}
            self.assertEqual(actual, private.DELTA)
            self.assertIn("const SchemaVersion = 11", (root / private.STORE).read_text())
            self.assertIn("privateEvolutionProbePair()", (root / private.REGISTRY).read_text())
            self.assertEqual((root / private.FIXTURE).read_bytes(), before[private.FIXTURE])
            with self.assertRaisesRegex(ValueError, "already exists"):
                private.overlay(root)
        self.assertEqual(before, {name: (ROOT / name).read_bytes() for name in paths})
        up, down = schema_route(10, 11)[0], schema_route(11, 10)[0]
        self.assertEqual(up["source_fingerprint"], down["target_fingerprint"])
        self.assertEqual(up["target_fingerprint"], down["source_fingerprint"])

    def test_anchor_drift_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "source"
            for content in ("unknown", "anchor anchor"):
                p.write_text(content)
                with self.assertRaisesRegex(ValueError, "anchor changed"):
                    demo.replace(root, "source", "anchor", "replacement")
                self.assertEqual(p.read_text(), content)


if __name__ == "__main__":
    unittest.main()
