"""Offline BOB workspace and maintenance adapter regressions."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import bob_maintenance as maintenance
from bob_workspace import file_record, prepare_bundle, source_identity, workspace, export_bundle, import_bundle_receipt

PROJECT = "user-1001"


def git(path, *argv):
    return subprocess.check_output(["git", "-C", str(path), *argv],
                                   stderr=subprocess.DEVNULL, text=True).strip()


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root/"source"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        (self.repo/"tracked").write_text("synthetic source")
        git(self.repo, "add", "tracked")
        git(self.repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@localhost",
            "commit", "-qm", "fixture")
        self.head = git(self.repo,"rev-parse","HEAD")

    def test_source_and_bundle_identity(self):
        bundle = self.root/"source.bundle"
        git(self.repo, "bundle", "create", str(bundle), "HEAD")
        receipt = file_record(bundle)
        dest = self.root/"clone"
        actual = prepare_bundle(bundle, receipt["sha256"], dest, self.head)
        self.assertEqual(actual["commit"], self.head)
        self.assertEqual(actual["tree"], source_identity(self.repo,self.head)["tree"])
        with self.assertRaises(ValueError):
            prepare_bundle(bundle,receipt["sha256"],dest,self.head)
        with self.assertRaises(ValueError):
            prepare_bundle(bundle,"0"*64,self.root/"bad",self.head)

    def test_portable_bundle_receipt_and_relocated_bytes(self):
        import shutil
        result=export_bundle(self.repo,self.head,self.root/"export")
        receipt=self.root/"export/index.json"
        moved=self.root/"received.bundle"
        shutil.copyfile(result["bundle"]["path"],moved)
        digest=file_record(receipt)["sha256"]
        report=import_bundle_receipt(receipt,digest,moved,self.root/"import",self.head)
        self.assertEqual(report["source"]["tree"],result["source"]["tree"])
        self.assertEqual(report["bundle"]["path"],str(moved))
        self.assertNotEqual(report["source"]["root"],result["source"]["root"])
        with self.assertRaises(ValueError):
            import_bundle_receipt(receipt,"0"*64,moved,self.root/"bad",self.head)
        self.assertFalse((self.root/"bad").exists())
        moved.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            import_bundle_receipt(receipt,digest,moved,self.root/"bad",self.head)
        self.assertFalse((self.root/"bad").exists())

    def test_bundle_pipeline_uses_prepared_source(self):
        from bob_pipeline import compile_pipeline,run_pipeline,inspect_pipeline
        from bob_workspace import write_json
        manifest={"schema_version":1,"source":{"root":str(self.repo),"commit":self.head},
                  "stages":[{"id":"bundle","kind":"source-bundle"},
                            {"id":"prepare","kind":"source-prepare","bundle_from":"bundle"},
                            {"id":"checks","kind":"workspace-from-source","source_from":"prepare",
                             "checks":["workspace"],"build":False}]}
        directory=self.root/"pipeline"
        plan,_=compile_pipeline(manifest)
        def checks(root,commit,output,**kwargs):
            self.assertEqual(root,str(directory/"prepare/checkout"))
            self.assertEqual(commit,self.head)
            output.mkdir()
            result={"verdict":"PASS"}
            write_json(output/"index.json",result)
            return result
        with patch("bob_pipeline.workspace",side_effect=checks) as checked:
            result=run_pipeline(manifest,plan["plan_sha256"],directory,stop_after="bundle")
            self.assertEqual(result["verdict"],"PAUSED")
            checked.assert_not_called()
            result=run_pipeline(manifest,plan["plan_sha256"],directory,resume=True)
            self.assertEqual(result["verdict"],"PASS")
            checked.assert_called_once()
        self.assertEqual(inspect_pipeline(directory,plan["plan_sha256"])["verdict"],"RECORDED_COMPLETE")

    def test_reviewed_receipt_rejects_duplicate_fields(self):
        from bob_workspace import read_reviewed_object
        receipt=self.root/"receipt.json"
        receipt.write_text('{"verdict":"FAIL","verdict":"PASS"}')
        with self.assertRaises(ValueError):
            read_reviewed_object(receipt,file_record(receipt)["sha256"])

    def test_dirty_and_wrong_source(self):
        with self.assertRaises(ValueError):
            source_identity(self.repo,"0"*40)
        (self.repo/"extra").write_text("changed")
        with self.assertRaises(ValueError):
            source_identity(self.repo,self.head)

    def test_test_batch_stops_and_persists_receipt(self):
        output = self.root/"reports"
        with patch("bob_workspace.invoke",return_value={"verdict":"FAIL","exit_code":1}) as call:
            result = workspace(self.repo,self.head,output,checks=["mcp-python","bob"],build=True)
        self.assertEqual(result["verdict"],"FAIL")
        call.assert_called_once()
        self.assertEqual(json.loads((output/"index.json").read_text()),result)

    def test_observe_wrong_installed_identity(self):
        with patch("bob_maintenance.observed_json",return_value=(
            {"verdict":"OBSERVED","exit_code":0},{"commit":"0"*40})) as call:
            result=maintenance.observe(self.repo,self.head,self.root/"observe",
                                        project=PROJECT,installed_commit=self.head)
        call.assert_called_once()
        self.assertEqual(result["verdict"],"REVIEW_REQUIRED")

    def test_plan_rejects_mismatch_without_dispatch(self):
        candidate=self.root/"candidate"
        candidate.write_bytes(b"synthetic candidate")
        with patch("bob_maintenance.invoke") as call:
            with self.assertRaises(ValueError):
                maintenance.plan(self.repo,self.head,self.root/"plan",project=PROJECT,
                    action="upgrade",candidate=candidate,digest="0"*64)
            with self.assertRaises(ValueError):
                maintenance.plan(self.repo,self.head,self.root/"plan",project=PROJECT,
                    action="apply",candidate=candidate,digest=file_record(candidate)["sha256"])
            call.assert_not_called()

    def test_plan_projection(self):
        path=self.root/"plan.log"
        path.write_text('maintenance_preflight=KNOWN_LXC255_POLICY_BYTES_REVIEW_REQUIRED\n')
        self.assertEqual(maintenance.plan_summary(path)["readiness"],"REVIEW_REQUIRED")
        path.write_text(json.dumps({"ready":False,"blockers":[{"code":"UPGRADE_NATIVE_QUARANTINE_UNVERIFIED","detail":"private detail"},"NATIVE_REVIEW_REQUIRED"]})
                        +'\nboxweave-v1 installer: UPGRADE_COMMAND_REFUSED_OR_UNVERIFIED: see review\n')
        result=maintenance.plan_summary(path)
        self.assertEqual(result["readiness"],"NOT_READY")
        self.assertIn("UPGRADE_NATIVE_QUARANTINE_UNVERIFIED",result["diagnostic_codes"])
        self.assertIn("NATIVE_REVIEW_REQUIRED",result["diagnostic_codes"])
        self.assertNotIn("private detail",str(result))
        self.assertFalse(result["approval_granted"])
        path.write_text(json.dumps({"project":PROJECT,"state":"MATCH","repairable":False,"settings":[]}))
        result=maintenance.plan_summary(path)
        self.assertEqual(result["project_policy"]["state"],"MATCH")
        self.assertFalse(result["project_policy"]["repairable"])
        self.assertEqual(result["readiness"],"UNVERIFIED")
        path.write_text("BoxWeave uninstaller: no matching original scoped retirement audit\n")
        self.assertEqual(maintenance.plan_summary(path)["local_classifications"],
                         ["NO_MATCHING_ORIGINAL_RETIREMENT"])

    def test_historical_retirement_refusal_is_not_ready(self):
        path=self.root/"plan.log"
        for marker in ("ledger.sqlite.artifact-stage","ledger.sqlite.file-stage"):
            path.write_text("BoxWeave uninstaller: unrecognized owned state file: "+marker+"\n")
            result=maintenance.plan_summary(path)
            self.assertEqual(result["readiness"],"NOT_READY")
            self.assertEqual(result["state_layout_marker"],marker)
            self.assertFalse(result["approval_granted"])
        path.write_text("BoxWeave uninstaller: unrecognized owned state file: private-other\n")
        result=maintenance.plan_summary(path)
        self.assertEqual(result["readiness"],"NOT_READY")
        self.assertNotIn("state_layout_marker",result)
        self.assertNotIn("private-other",str(result))
        path.write_text("BoxWeave uninstaller: no matching original scoped retirement audit\n")
        self.assertEqual(maintenance.plan_summary(path)["readiness"],"NOT_READY")

    def test_retirement_requires_matching_installed_source(self):
        with patch("bob_maintenance.source_identity"),patch("bob_maintenance.subprocess.check_output",
                    return_value=json.dumps({"commit":"0"*40}).encode()),patch("bob_maintenance.invoke") as call:
            for action in ("retirement","retirement-resume","project-repair"):
                with self.assertRaisesRegex(ValueError,"matching installed-source"):
                    maintenance.plan(self.repo,self.head,self.root/"plan",project=PROJECT,action=action)
            call.assert_not_called()
        self.assertFalse((self.root/"plan").exists())

    def test_explicit_historical_preparation_is_read_only(self):
        candidate=self.root/"candidate"
        candidate.write_bytes(b"candidate")
        installed="1"*40
        def invoke(root,argv,log,timeout):
            log.write_text(json.dumps({"project":PROJECT,"state":"DRIFT","repairable":True,"settings":[]}))
            return {"verdict":"PASS","exit_code":0}
        with patch("bob_maintenance.source_identity"),patch("bob_maintenance.subprocess.check_output",
                side_effect=[json.dumps({"commit":installed}).encode(),
                    json.dumps({"native_project":PROJECT,"build_commit":installed,"service_active":False}).encode(),
                    json.dumps({"phase":"IDLE"}).encode(),json.dumps({"commit":self.head}).encode()]),patch(
                "bob_maintenance.invoke",side_effect=invoke) as call:
            result=maintenance.plan(self.repo,self.head,self.root/"preparation",project=PROJECT,
                action="upgrade-preparation",candidate=candidate,digest=file_record(candidate)["sha256"],installed_commit=installed)
        argv=call.call_args.args[1]
        self.assertEqual(argv[:5],[str(candidate),"recover","--project-repair","--prepare-upgrade","--plan"])
        self.assertNotIn("--apply",argv)
        self.assertNotIn("--approve-local",argv)
        self.assertEqual(result["installed_commit"],installed)
        self.assertTrue(result["requires_stopped_controller"])
        self.assertTrue(result["requires_review"])
        self.assertEqual(result["verdict"],"PLAN_RETURNED_REVIEW_REQUIRED")
        self.assertFalse(result["diagnostic"]["approval_granted"])

    def test_historical_preparation_refuses_unverified_source_and_native_blocked_result(self):
        candidate=self.root/"candidate"
        candidate.write_bytes(b"candidate")
        digest=file_record(candidate)["sha256"]
        installed="1"*40
        with patch("bob_maintenance.source_identity"),patch("bob_maintenance.subprocess.check_output",
                return_value=json.dumps({"commit":"2"*40}).encode()),patch("bob_maintenance.invoke") as call:
            with self.assertRaises(ValueError):
                maintenance.plan(self.repo,self.head,self.root/"wrong",project=PROJECT,action="upgrade-preparation",
                    candidate=candidate,digest=digest,installed_commit=installed)
            call.assert_not_called()
        def blocked(root,argv,log,timeout):
            log.write_text(json.dumps({"project":PROJECT,"state":"UNVERIFIED","repairable":False,"settings":[]}))
            return {"verdict":"PASS","exit_code":0}
        with patch("bob_maintenance.source_identity"),patch("bob_maintenance.subprocess.check_output",
                side_effect=[json.dumps({"commit":installed}).encode(),
                    json.dumps({"native_project":PROJECT,"build_commit":installed,"service_active":False}).encode(),
                    json.dumps({"phase":"IDLE"}).encode(),json.dumps({"commit":self.head}).encode()]),patch(
                "bob_maintenance.invoke",side_effect=blocked):
            result=maintenance.plan(self.repo,self.head,self.root/"blocked",project=PROJECT,action="upgrade-preparation",
                candidate=candidate,digest=digest,installed_commit=installed)
        self.assertEqual(result["verdict"],"PLAN_REFUSED_OR_UNAVAILABLE")

    def test_preparation_does_not_invoke_candidate_when_controller_is_not_stopped_or_idle(self):
        candidate=self.root/"candidate"
        candidate.write_bytes(b"candidate")
        digest=file_record(candidate)["sha256"]
        installed="1"*40
        for n,(status,phase,code) in enumerate((
                (True,"IDLE","CONTROLLER_NOT_VERIFIED_STOPPED"),
                (None,"IDLE","CONTROLLER_NOT_VERIFIED_STOPPED"),
                (False,"DRAINING","ORIGINAL_FORWARD_NOT_VERIFIED_IDLE"))):
            with patch("bob_maintenance.source_identity"),patch("bob_maintenance.subprocess.check_output",
                    side_effect=[json.dumps({"commit":installed}).encode(),
                                 json.dumps({"native_project":PROJECT,"build_commit":installed,"service_active":status}).encode(),
                                 json.dumps({"phase":phase}).encode()]) as read,patch("bob_maintenance.invoke") as call:
                result=maintenance.plan(self.repo,self.head,self.root/("blocked-"+str(n)),project=PROJECT,
                    action="upgrade-preparation",candidate=candidate,digest=digest,installed_commit=installed)
                self.assertEqual(read.call_count,3)
                call.assert_not_called()
            self.assertEqual(result["verdict"],"PLAN_REFUSED_OR_UNAVAILABLE")
            self.assertEqual(result["plan"]["verdict"],"NOT_RUN")
            self.assertIn(code,result["diagnostic"]["local_classifications"])
            self.assertFalse(result["diagnostic"]["approval_granted"])

    def test_plan_is_never_approval(self):
        (self.repo/"install.sh").write_text("#!/bin/sh\nexit 0\n")
        candidate=self.root/"candidate"
        candidate.write_bytes(b"synthetic candidate")
        with patch("bob_maintenance.subprocess.check_output",return_value=json.dumps({"commit":self.head}).encode()) as _:
            # source_identity uses git; stub that separately to isolate native plan construction.
            with patch("bob_maintenance.source_identity"), patch("bob_maintenance.invoke",
                   return_value={"verdict":"PASS","exit_code":0}) as call:
                result=maintenance.plan(self.repo,self.head,self.root/"plan",project=PROJECT,
                    action="upgrade",candidate=candidate,digest=file_record(candidate)["sha256"])
        argv=call.call_args.args[1]
        self.assertIn("--plan",argv)
        self.assertIn("--upgrade",argv)
        self.assertNotIn("--apply",argv)
        self.assertTrue(result["requires_review"])
        self.assertEqual(result["verdict"],"PLAN_RETURNED_REVIEW_REQUIRED")
