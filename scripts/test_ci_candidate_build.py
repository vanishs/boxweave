"""Offline calibration of the candidate gate; mocked binary, real fixture SQLite."""
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ci_candidate_build as gate

SOURCE = "a" * 40
VERSION = "1.0.0-rc.15"


class CandidateBuildTests(unittest.TestCase):
    def setUp(self):
        contract = patch.object(gate, "source_contract", return_value={
            "filesystem_layout": 2, "forward_baseline": "scoped-evolution-v1",
            "state_schema": 10})
        self.contract = contract.start()
        self.addCleanup(contract.stop)

    def test_private_sqlite_oracle(self):
        for case in ("ok", "identity", "baseline", "build-schema",
                     "delivery-missing", "delivery-disabled", "delivery-integer", "delivery-string",
                     "layout-missing", "layout-old", "layout-float", "layout-string", "unknown-field", "ready", "schema", "missing", "retired", "operation", "status"):
            with self.subTest(case=case), TemporaryDirectory() as temp:
                root = Path(temp)
                binary = root / "fixture"
                binary.touch()

                def output(args):
                    self.assertEqual(args[0], str(binary))
                    if args[1] == "build-info":
                        info = {"filesystem_layout": 2, "version": VERSION, "commit": "b"*40 if case == "identity" else SOURCE,
                                "forward_baseline": "old" if case == "baseline" else "scoped-evolution-v1",
                                "state_schema": 7 if case == "build-schema" else 10,
                                "artifact_host_delivery": True}
                        if case == "delivery-missing":
                            del info["artifact_host_delivery"]
                        elif case == "delivery-disabled":
                            info["artifact_host_delivery"] = False
                        elif case == "delivery-integer":
                            info["artifact_host_delivery"] = 1
                        elif case == "delivery-string":
                            info["artifact_host_delivery"] = "true"
                        elif case == "layout-missing":
                            del info["filesystem_layout"]
                        elif case == "layout-old":
                            info["filesystem_layout"] = 1
                        elif case == "layout-float":
                            info["filesystem_layout"] = 2.0
                        elif case == "layout-string":
                            info["filesystem_layout"] = "2"
                        elif case == "unknown-field":
                            info["unexpected"] = True
                        return json.dumps(info).encode()
                    self.assertEqual(args[1:3], ["status", "-db"])
                    self.assertEqual(args[4:], ["-project", "no-project", "-incus-socket", "/unavailable-incus"])
                    path = Path(args[3])
                    self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
                    if case == "status":
                        raise subprocess.CalledProcessError(1, args)
                    with sqlite3.connect(path) as db:
                        db.execute("CREATE TABLE schema_version (version INTEGER)")
                        db.execute("INSERT INTO schema_version VALUES (?)", (7 if case == "schema" else 10,))
                        for table in gate.REQUIRED - ({"owned_boxes"} if case == "missing" else set()):
                            db.execute(f"CREATE TABLE {table} (id INTEGER)")
                        if case == "retired":
                            db.execute("CREATE TABLE network_ipv4_retirement_old (id INTEGER)")
                        if case == "operation":
                            db.execute("INSERT INTO operations VALUES (1)")
                    return json.dumps({"ready": case == "ready"}).encode()

                with patch.object(gate.subprocess, "check_output", side_effect=output):
                    if case == "ok":
                        gate.smoke(binary, VERSION, SOURCE, root)
                    else:
                        with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                            gate.smoke(binary, VERSION, SOURCE, root)
                self.assertEqual(list(root.iterdir()), [binary])


    def test_lab_marker_refused_before_candidate_sqlite_smoke(self):
        # A dedicated synthetic fixture binary is never a release candidate.
        info = {"filesystem_layout": 2, "version": VERSION, "commit": SOURCE,
                "forward_baseline": "scoped-evolution-v1",
                "state_schema": 10, "artifact_host_delivery": True}
        for marker in (True, False, 1, "true"):
            with self.subTest(marker=marker), TemporaryDirectory() as temp:
                binary = Path(temp)/"fixture"
                binary.touch()
                with patch.object(gate.subprocess, "check_output",
                                  return_value=json.dumps({**info, "unknown_lab_enabled": marker}).encode()) as probe:
                    with self.assertRaisesRegex(ValueError, "candidate build-info mismatch"):
                        gate.smoke(binary, VERSION, SOURCE, Path(temp))
                    probe.assert_called_once_with([str(binary), "build-info"])
                self.assertEqual(list(Path(temp).iterdir()),[binary])


    def test_exact_build_arguments(self):
        for arch, version in (("amd64", VERSION), ("arm64", "1.0.0")):
            with self.subTest(arch=arch), TemporaryDirectory() as temp:
                binary = Path(temp) / "candidate"
                binary.touch()
                with patch.object(gate.subprocess, "check_output", side_effect=[SOURCE, arch, "1"]), \
                        patch.object(gate.subprocess, "run") as run, patch.object(gate, "smoke") as smoke, \
                        patch.object(gate.release_licenses, "check_binary") as licenses:
                    gate.build(version, SOURCE, arch, binary, Path(temp))
                    self.assertEqual(run.call_args.args[0], [
                        "go", "build", "-trimpath", "-buildvcs=false", "-ldflags",
                        f"-X main.version={version} -X main.commit={SOURCE} -buildid=",
                        "-o", str(binary), "./cmd/boxweave"])
                    self.assertTrue(run.call_args.kwargs["check"])
                    self.assertEqual(run.call_args.kwargs["env"]["CGO_ENABLED"], "1")
                    licenses.assert_called_once_with(Path.cwd(), binary, arch)
                    smoke.assert_called_once_with(binary, version, SOURCE, Path(temp))

    def test_refuses_wrong_source_arch_cgo(self):
        for responses in (["b"*40], [SOURCE, "arm64"], [SOURCE, "amd64", "0"]):
            with self.subTest(responses=responses), patch.object(gate.subprocess, "check_output", side_effect=responses), \
                    patch.object(gate.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    gate.build(VERSION, SOURCE, "amd64", Path("candidate"), Path("."))
                run.assert_not_called()

    def test_invalid_inputs(self):
        for version, source, arch in (("bad", SOURCE, "amd64"), (VERSION, "bad", "amd64"), (VERSION, SOURCE, "386")):
            with patch.object(gate.subprocess, "check_output") as check:
                with self.assertRaises(ValueError):
                    gate.build(version, source, arch, Path("candidate"), Path("."))
                check.assert_not_called()


class SourceContractTests(unittest.TestCase):
    def test_candidate_revision_not_controller_or_worktree(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.check_output(["git", "-C", temp, *args], text=True).strip()
            git("init", "-q")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "fixture")
            def write(path, content):
                p = root / path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content)
            write("cmd/boxweave/main.go", "BuildIdentity{FilesystemLayout: hostlayout.LayoutV2, Version: version}")
            write("internal/hostlayout/root.go", "const (\n LayoutV2 = 2\n)\n")
            write("internal/install/forward_upgrade_plan.go", 'const ForwardBaseline = "old-baseline"\n')
            write("internal/state/store.go", "const SchemaVersion = 9\n")
            git("add", ".")
            git("commit", "-qm", "old")
            old = git("rev-parse", "HEAD")
            write("internal/state/store.go", "const SchemaVersion = nextSchemaVersion\n")
            write("internal/state/schema_next.go", "const nextSchemaVersion = 10\n")
            write("internal/install/forward_upgrade_plan.go", 'const ForwardBaseline = "new-baseline"\n')
            write("cmd/boxweave/main.go", "BuildIdentity{LANProtocol: install.LANProtocol, FilesystemLayout: hostlayout.LayoutV2, Version: version}")
            write("internal/install/build.go", 'const LANProtocol = "scoped-lan-v1"\n')
            git("add", ".")
            git("commit", "-qm", "new")
            new = git("rev-parse", "HEAD")
            write("internal/state/store.go", "const SchemaVersion = 999\n")
            self.assertEqual(gate.source_contract(root, old), {
                "filesystem_layout": 2, "forward_baseline": "old-baseline", "state_schema": 9})
            self.assertEqual(gate.source_contract(root, new), {
                "filesystem_layout": 2, "forward_baseline": "new-baseline", "state_schema": 10,
                "lan_protocol": "scoped-lan-v1"})
            write("internal/state/schema_next.go", "const nextSchemaVersion = 10 + 1\n")
            write("internal/state/store.go", "const SchemaVersion = nextSchemaVersion\n")
            git("add", ".")
            git("commit", "-qm", "unsupported")
            with self.assertRaisesRegex(ValueError, "unsupported candidate build contract"):
                gate.source_contract(root, git("rev-parse", "HEAD"))


if __name__ == "__main__":
    unittest.main()
