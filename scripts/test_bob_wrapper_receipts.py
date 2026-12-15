"""S2.5 offline receipt and real harmless subprocess review integration."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import bob_lifecycle as lifecycle
from bob_candidate import export_candidate, import_candidate, validate_import
from bob_pipeline import compile_pipeline, run_pipeline, inspect_pipeline
from bob_preflight import reviewed_candidate
from bob_workspace import file_record, source_identity, wrapper_record, write_json
from generate_install_wrapper import render, SOURCE_LAUNCHER

PROJECT = "user-1001"
HOST = "2" * 64
NATIVE = "3" * 64
REVIEW = "4" * 64
OLD = "5" * 40


class ReceiptIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "source"
        (self.root / "scripts").mkdir(parents=True)
        self.git("init", "-q")
        (self.root / "VERSION").write_text("1.3.1\n")
        (self.root / "install.sh").write_text("#!/bin/sh\nexit 0\n")
        (self.root / "uninstall.sh").write_text("#!/bin/sh\nexit 0\n")
        (self.root / "scripts/uninstall_core.py").write_text("pass\n")
        self.commit()
        self.binary = self.base / "candidate"
        self.binary.write_bytes(b"synthetic candidate bytes\n")
        for target, result in (("bob_candidate.platform.machine", "x86_64"),
                               ("bob_candidate.platform.system", "Linux")):
            patcher = patch(target, return_value=result)
            patcher.start()
            self.addCleanup(patcher.stop)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       text=True, stderr=subprocess.DEVNULL).strip()

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "fixture")
        self.head = self.git("rev-parse", "HEAD")

    def generated(self, code=b"pass\n"):
        (self.root / "scripts/install_core.py").write_bytes(code)
        (self.root / "install.sh").write_bytes(render(code))
        self.commit()

    def build_receipt(self, name="build.json", wrapper=None):
        path = self.base / name
        value = {"scope": "LOCAL_SOURCE_DEVELOPMENT_ONLY", "verdict": "PASS",
                 "source": source_identity(self.root, self.head),
                 "stages": [{"id": "build", "verdict": "PASS"}],
                 "candidate": {**file_record(self.binary), "commit": self.head,
                               "version": "1.3.1", "architecture": "amd64",
                               "wrapper": wrapper if wrapper is not None else wrapper_record(self.root)}}
        write_json(path, value)
        return path

    def portable(self):
        build = self.build_receipt()
        export_candidate(self.root, self.head, build, file_record(build)["sha256"], self.base / "export")
        path = self.base / "export/index.json"
        return path, file_record(path)["sha256"]

    def test_historical_inline_receipt_still_works(self):
        path, sha = self.portable()
        imported = import_candidate(self.root, self.head, path, sha, self.binary, self.base / "received")
        self.assertNotIn("core", imported["candidate"]["wrapper"])
        self.assertEqual(reviewed_candidate(self.base / "received/index.json", self.root, self.head,
                                            received=True)["sha256"], file_record(self.binary)["sha256"])

    def test_generated_core_bound_to_portable_receipt_and_legacy_shape_refused(self):
        self.generated()
        path, sha = self.portable()
        receipt = json.loads(path.read_text())
        core = receipt["candidate"]["wrapper"]["core"]
        self.assertEqual(core["sha256"], file_record(self.root / "scripts/install_core.py")["sha256"])
        self.assertNotIn("path", core)
        result = import_candidate(self.root, self.head, path, sha, self.binary, self.base / "received")
        self.assertEqual(result["candidate"]["wrapper"]["core"]["sha256"], core["sha256"])
        receipt["candidate"]["wrapper"].pop("core")
        bad = self.base / "old-shape.json"
        write_json(bad, receipt)
        with self.assertRaisesRegex(ValueError, "wrapper bytes differ"):
            validate_import(self.root, self.head, bad, file_record(bad)["sha256"], self.binary)
        build = self.build_receipt("old-build.json", file_record(self.root / "install.sh"))
        with self.assertRaisesRegex(ValueError, "wrapper bytes differ"):
            reviewed_candidate(build, self.root, self.head)

    def test_thin_checkout_binds_core_and_preserves_historical_shape(self):
        self.generated()
        (self.root / "install.sh").write_bytes(SOURCE_LAUNCHER)
        self.commit()
        old = wrapper_record(self.root)
        self.assertEqual(old["core"], file_record(self.root / "scripts/install_core.py"))
        (self.root / "scripts/install_core.py").write_bytes(b"print('new')\n")
        self.commit()
        self.assertNotEqual(old["core"]["sha256"], wrapper_record(self.root)["core"]["sha256"])
        (self.root / "scripts/install_core.py").unlink()
        self.commit()
        with self.assertRaises(FileNotFoundError):
            wrapper_record(self.root)

    def test_clean_committed_drift_and_missing_core_refused(self):
        self.generated()
        (self.root / "scripts/install_core.py").write_bytes(b"print('changed')\n")
        self.commit()
        source_identity(self.root, self.head)  # clean but internally inconsistent
        with self.assertRaisesRegex(ValueError, "regenerate"):
            wrapper_record(self.root)
        (self.root / "scripts/install_core.py").unlink()
        self.commit()
        source_identity(self.root, self.head)
        with self.assertRaises(FileNotFoundError):
            wrapper_record(self.root)

    def test_retirement_binding_changes_with_core(self):
        self.fixture_binary(self.binary, self.head)
        with patch("bob_lifecycle.INSTALLED", self.binary):
            binding = lifecycle.binding(self.root, self.head, "retirement", PROJECT)
        self.assertEqual(binding["wrapper"]["core"], file_record(self.root / "scripts/uninstall_core.py"))
        (self.root / "scripts/uninstall_core.py").write_text("print('new')\n")
        self.commit()
        self.fixture_binary(self.binary, self.head)
        with patch("bob_lifecycle.INSTALLED", self.binary):
            updated = lifecycle.binding(self.root, self.head, "retirement", PROJECT)
        self.assertNotEqual(binding["wrapper"]["core"], updated["wrapper"]["core"])
        self.assertEqual(binding["wrapper"]["sha256"], updated["wrapper"]["sha256"])

    def test_read_exact_stage_receipt_not_changed_json(self):
        path = self.build_receipt()
        sha = file_record(path)["sha256"]
        value = json.loads(path.read_text())
        value["note"] = "rewritten after review"
        path.unlink()
        write_json(path, value)
        with self.assertRaisesRegex(ValueError, "receipt bytes differ"):
            reviewed_candidate(path, self.root, self.head, receipt_sha=sha)

    def fixture_binary(self, path, commit):
        # Harmless executable: build-info / install-status only; all other
        # arguments exit nonzero. It cannot install or change any host state.
        payload = {"commit": commit}
        status = {"build_commit": commit, "native_project": PROJECT,
                  "service_active": True, "restart_required": False}
        script = ("#!/usr/bin/env python3\nimport sys,json,hashlib,pathlib\n"
                  "if sys.argv[1:] == ['build-info']:\n    print(json.dumps(" + repr(payload) + "))\n"
                  "elif sys.argv[1:] == ['install-status','-project'," + repr(PROJECT) + "]:\n"
                  "    v = " + repr(status) + "\n"
                  "    v['binary_sha256'] = hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()\n"
                  "    print(json.dumps(v))\n"
                  "else:\n    sys.exit(2)\n")
        path.write_text(script)
        path.chmod(0o700)

    def test_positive_candidate_import_to_install_and_upgrade_review(self):
        # Real adapter pipeline and real harmless child processes, not an
        # installed Controller, real native plan or lifecycle mutation.
        core = (
            "import sys,json,pathlib,hashlib,subprocess\n"
            "assert '--plan' in sys.argv and '--apply' not in sys.argv\n"
            "candidate = sys.argv[sys.argv.index('--local-binary')+1]\n"
            "sha = hashlib.sha256(pathlib.Path(candidate).read_bytes()).hexdigest()\n"
            "assert sha == sys.argv[sys.argv.index('--sha256')+1]\n"
            "commit = json.loads(subprocess.check_output([candidate,'build-info']))['commit']\n"
            "upgrade = '--upgrade' in sys.argv\n"
            "print('operation=' + ('forward upgrade' if upgrade else 'fresh install'))\n"
            "print('project=" + PROJECT + "')\n"
            "print('binary_sha256='+sha)\n"
            "print('host_machine_id_sha256=" + HOST + "')\n"
            "if upgrade:\n"
            "    old = hashlib.sha256(pathlib.Path(" + repr(str(self.base / "installed")) + ").read_bytes()).hexdigest()\n"
            "    print(json.dumps({'schema':1,'baseline':'scoped-v2-schema10-endpoint-forward-v1','project':"
            + repr(PROJECT) + ",'review_sha256':" + repr(REVIEW) + ",'ready':True,'blockers':[],"
            "'transition':'FORWARD','source':{'sha256':old,'build':{'commit':" + repr(OLD) +
            ",'forward_baseline':'scoped-v2-schema10-endpoint-forward-v1','state_schema':10}},'target':{'sha256':sha,'build':{'commit':commit,'forward_baseline':'scoped-v2-schema10-endpoint-forward-v1','state_schema':10}}}))\n"
            "    print('upgrade_review_sha256=" + REVIEW + "')\n"
            "else:\n"
            "    print('scoped_fresh_review_sha256=" + REVIEW + "')\n"
            "    print('Reviewed scoped native preparation: '+json.dumps({'Project':"
            + repr(PROJECT) + ",'HostSHA256':" + repr(NATIVE) + ",'ReviewSHA256':"
            + repr(REVIEW) + ",'Mode':'SCOPED_PEER_FRESH_V2'}))\n"
            "print('PLAN_ONLY: no persistent host changes')\n"
        ).encode()
        self.generated(core)
        self.fixture_binary(self.binary, self.head)
        installed = self.base / "installed"
        self.fixture_binary(installed, OLD)
        path, sha = self.portable()
        for action in ("install", "upgrade"):
            with self.subTest(action=action), patch("bob_lifecycle.INSTALLED", installed), patch(
                    "bob_lifecycle.local_host_digests", return_value=(HOST, NATIVE)):
                manifest = {"schema_version": 1, "source": {"root": str(self.root), "commit": self.head},
                            "stages": [
                                {"id": "receive", "kind": "candidate-import", "receipt": str(path),
                                 "receipt_sha256": sha, "binary": str(self.binary)},
                                {"id": "review", "kind": "lifecycle-review", "action": action,
                                 "project": PROJECT, "build_from": "receive",
                                 "installed_commit": OLD if action == "upgrade" else None,
                                 "issue": None, "original": None}]}
                plan, _ = compile_pipeline(manifest)
                directory = self.base / action
                result = run_pipeline(manifest, plan["plan_sha256"], directory)
                self.assertEqual([s["verdict"] for s in result["stages"]],
                                 ["PASS", "PLAN_READY_FOR_EXPLICIT_REVIEW"])
                receipt = json.loads((directory / "review/review.json").read_text())
                self.assertFalse(receipt["approval_granted"])
                self.assertEqual(receipt["binding"]["binary"]["sha256"], file_record(self.binary)["sha256"])
                self.assertEqual(receipt["binding"]["wrapper"], wrapper_record(self.root))
                self.assertEqual(receipt["binding"]["binary"]["path"],
                                 str(directory / "receive/boxweave-local"))
                self.assertFalse((directory / "review/apply").exists())
                observed = inspect_pipeline(directory, plan["plan_sha256"])
                self.assertEqual(observed["verdict"], "REVIEW_REQUIRED")


if __name__ == "__main__":
    unittest.main()
