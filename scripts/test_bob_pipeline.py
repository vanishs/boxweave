"""Typed pipeline composition, evidence and phase-gate regressions."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bob_pipeline import compile_pipeline, run_pipeline, inspect_pipeline, directory_lock
from bob_workspace import write_json
from test_mcp_workflow import manifest as mcp_manifest, DATA

HEAD="a"*40
TREE="b"*40


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/"source"
        self.source.mkdir()
        self.identity={"root":str(self.source),"commit":HEAD,"tree":TREE}
        self.patch=patch("bob_pipeline.source_identity",return_value=self.identity)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.manifest={"schema_version":1,"source":{"root":str(self.source),"commit":HEAD},
                       "stages":[{"id":"build","kind":"workspace","checks":["workspace"],"build":True},
                                 {"id":"plan","kind":"maintenance-preflight","build_from":"build",
                                  "project":"user-1001","action":"install","installed_source":None}]}

    def test_deterministic_plan_and_reject_changed(self):
        plan,_=compile_pipeline(self.manifest)
        self.assertEqual(plan,compile_pipeline(self.manifest)[0])
        changed=copy.deepcopy(self.manifest)
        changed["stages"][0]["checks"]=["bob"]
        with self.assertRaises(ValueError):
            run_pipeline(changed,plan["plan_sha256"],self.root/"run")
        self.assertFalse((self.root/"run").exists())

    def test_invalid_dependency_and_effect_stage(self):
        for transform in (
            lambda m:m["stages"][1].update(build_from="missing"),
            lambda m:m["stages"][0].update(build=False),
            lambda m:m["stages"][1].update(kind="apply"),
            lambda m:m["stages"].reverse(),
            lambda m:m["stages"].append({"id":"after","kind":"native-lane-plan","lane":"scoped"}),
        ):
            m=copy.deepcopy(self.manifest)
            transform(m)
            with self.assertRaises(ValueError):
                compile_pipeline(m)

    def test_explicit_preparation_is_terminal_and_binds_historical_identity(self):
        installed="d"*40
        manifest=copy.deepcopy(self.manifest)
        manifest["stages"][1].update(action="upgrade-preparation",
                                     installed_source={"root":str(self.source),"commit":installed})
        with patch("bob_pipeline.source_identity",side_effect=lambda root,commit:
                   {"root":str(root),"commit":commit,"tree":TREE}):
            plan,_=compile_pipeline(manifest)
            self.assertEqual(plan["stages"][1]["installed_source"]["commit"],installed)
            self.assertEqual(plan["stages"][1]["action"],"upgrade-preparation")
            manifest["stages"][1]["installed_source"]["commit"]=HEAD
            with self.assertRaises(ValueError):
                compile_pipeline(manifest)

    def test_build_receipt_passed_and_review_gate(self):
        def build(root,commit,output,**kwargs):
            output.mkdir()
            value={"verdict":"PASS"}
            write_json(output/"index.json",value)
            return value
        def preflight(root,commit,output,**kwargs):
            self.assertEqual(kwargs["build_receipt"],self.root/"run"/"build"/"index.json")
            output.mkdir()
            value={"verdict":"REVIEW_REQUIRED"}
            write_json(output/"index.json",value)
            return value
        plan,_=compile_pipeline(self.manifest)
        with patch("bob_pipeline.workspace",side_effect=build),patch("bob_pipeline.preflight",side_effect=preflight):
            result=run_pipeline(self.manifest,plan["plan_sha256"],self.root/"run")
        self.assertEqual(result["verdict"],"REVIEW_REQUIRED")
        self.assertEqual([x["verdict"] for x in result["stages"]],["PASS","REVIEW_REQUIRED"])
        observed=inspect_pipeline(self.root/"run",plan["plan_sha256"])
        self.assertEqual(observed["verdict"],"REVIEW_REQUIRED")
        self.assertTrue(all(x["state"]=="RECORDED_RESULT" for x in observed["stages"]))
        (self.root/"run"/"build"/"index.json").write_text("{}")
        with self.assertRaises(ValueError):
            inspect_pipeline(self.root/"run",plan["plan_sha256"])

    def test_interrupted_intent_is_not_automatically_replayed(self):
        plan,_=compile_pipeline(self.manifest)
        with patch("bob_pipeline.workspace",side_effect=ValueError("fixture failure")),patch("bob_pipeline.preflight") as later:
            result=run_pipeline(self.manifest,plan["plan_sha256"],self.root/"run")
        self.assertEqual(result["remaining"],["plan"])
        later.assert_not_called()
        observed=inspect_pipeline(self.root/"run",plan["plan_sha256"])
        self.assertEqual([x["state"] for x in observed["stages"]],
                         ["INTENT_WITHOUT_RESULT","NO_RECORDED_INTENT"])
        with self.assertRaises(FileExistsError):
            run_pipeline(self.manifest,plan["plan_sha256"],self.root/"run")

    def test_mcp_authority_and_binding(self):
        m=mcp_manifest()
        source=self.root/"bytes"
        source.write_bytes(DATA)
        m["stages"][0]["source_file"]=str(source)
        self.manifest["stages"].insert(1,{"id":"flow","kind":"mcp-workflow","manifest":m})
        self.manifest["stages"].insert(2,{"id":"inspect","kind":"continue-review","workflow_from":"flow"})
        plan,_=compile_pipeline(self.manifest)
        self.assertTrue(plan["requires_mcp"])
        self.assertNotIn("content_base64",str(plan))
        with self.assertRaises(ValueError):
            run_pipeline(self.manifest,plan["plan_sha256"],self.root/"run")
        self.assertFalse((self.root/"run").exists())

    def test_explicit_pause_resumes_only_unstarted_suffix(self):
        self.manifest["stages"].insert(0,{"id":"lane","kind":"native-lane-plan","lane":"scoped"})
        plan,_=compile_pipeline(self.manifest)
        directory=self.root/"run"
        def build(root,commit,output,**kwargs):
            output.mkdir()
            value={"verdict":"PASS"}
            write_json(output/"index.json",value)
            return value
        def preflight(root,commit,output,**kwargs):
            self.assertTrue((directory/"build/index.json").is_file())
            output.mkdir()
            value={"verdict":"REVIEW_REQUIRED"}
            write_json(output/"index.json",value)
            return value
        with patch("bob_pipeline.workspace",side_effect=build) as b, patch("bob_pipeline.preflight",side_effect=preflight) as p:
            result=run_pipeline(self.manifest,plan["plan_sha256"],directory,stop_after="lane")
            self.assertEqual(result["verdict"],"PAUSED")
            b.assert_not_called()
            p.assert_not_called()
            result=run_pipeline(self.manifest,plan["plan_sha256"],directory,resume=True,stop_after="build")
            self.assertEqual(result["verdict"],"PAUSED")
            b.assert_called_once()
            p.assert_not_called()
            before=(directory/"build.result.json").read_bytes()
            self.assertEqual(inspect_pipeline(directory,plan["plan_sha256"])["remaining"],["plan"])
            result=run_pipeline(self.manifest,plan["plan_sha256"],directory,resume=True)
            self.assertEqual(result["verdict"],"REVIEW_REQUIRED")
            b.assert_called_once()
            p.assert_called_once()
            self.assertEqual((directory/"build.result.json").read_bytes(),before)
            with self.assertRaises(ValueError):
                run_pipeline(self.manifest,plan["plan_sha256"],directory,resume=True)

    def test_refuse_missing_or_tampered_pause_and_lock(self):
        m={**self.manifest,"stages":[{"id":"one","kind":"native-lane-plan","lane":"scoped"},
                                     {"id":"two","kind":"native-lane-plan","lane":"scoped"}]}
        plan,_=compile_pipeline(m)
        directory=self.root/"run"
        run_pipeline(m,plan["plan_sha256"],directory,stop_after="one")
        with directory_lock(directory):
            with self.assertRaises(BlockingIOError):
                run_pipeline(m,plan["plan_sha256"],directory,resume=True)
            with self.assertRaises(BlockingIOError):
                inspect_pipeline(directory,plan["plan_sha256"])
        marker=directory/"pause-01.json"
        saved=marker.read_bytes()
        marker.write_text("{}")
        with self.assertRaises(ValueError):
            run_pipeline(m,plan["plan_sha256"],directory,resume=True)
        marker.write_bytes(saved)
        write_json(directory/"two.intent.json",{"id":"two","kind":"native-lane-plan",
                                              "plan_sha256":plan["plan_sha256"]})
        self.assertEqual(inspect_pipeline(directory,plan["plan_sha256"])["verdict"],"REVIEW_REQUIRED")
        with self.assertRaises(ValueError):
            run_pipeline(m,plan["plan_sha256"],directory,resume=True)

    def test_unrecorded_directory_and_changed_plan_refuse_resume(self):
        m={**self.manifest,"stages":[{"id":"one","kind":"native-lane-plan","lane":"scoped"},
                                     {"id":"two","kind":"native-lane-plan","lane":"scoped"}]}
        plan,_=compile_pipeline(m)
        directory=self.root/"run"
        run_pipeline(m,plan["plan_sha256"],directory,stop_after="one")
        changed=copy.deepcopy(m)
        changed["stages"][1]["id"]="different"
        with self.assertRaises(ValueError):
            run_pipeline(changed,plan["plan_sha256"],directory,resume=True)
        (directory/"two").mkdir()
        with self.assertRaises(ValueError):
            run_pipeline(m,plan["plan_sha256"],directory,resume=True)

    def test_resume_binds_actual_workflow_journal(self):
        from types import SimpleNamespace
        m=mcp_manifest()
        fixture=self.root/"bytes"
        fixture.write_bytes(DATA)
        m["stages"][0]["source_file"]=str(fixture)
        manifest={**self.manifest,"stages":[
            {"id":"delivery","kind":"mcp-workflow","manifest":m},
            {"id":"review","kind":"continue-review","workflow_from":"delivery"}]}
        plan,_=compile_pipeline(manifest)
        directory=self.root/"run"
        client=SimpleNamespace(allow_mutations=True)
        def execute(client,case,journal,run_id):
            journal.write_bytes(b"synthetic original journal")
            return {"run_id":run_id}
        def compact(report,plan,journal):
            return {"verdict":"PASS","journal":str(journal),"run_id":report["run_id"]}
        with patch("bob_pipeline.execute",side_effect=execute),patch("bob_pipeline.compact_result",side_effect=compact),patch("bob_pipeline.review",return_value={"verdict":"RECORDED_COMPLETE"}) as checked:
            result=run_pipeline(manifest,plan["plan_sha256"],directory,client=client,disposable=True,stop_after="delivery")
            self.assertEqual(result["verdict"],"PAUSED")
            journal=directory/"delivery/workflow.jsonl"
            saved=journal.read_bytes()
            journal.write_bytes(saved+b"changed")
            with self.assertRaises(ValueError):
                inspect_pipeline(directory,plan["plan_sha256"])
            with self.assertRaises(ValueError):
                run_pipeline(manifest,plan["plan_sha256"],directory,client=client,disposable=True,resume=True)
            checked.assert_not_called()
            journal.write_bytes(saved)
            result=run_pipeline(manifest,plan["plan_sha256"],directory,client=client,disposable=True,resume=True)
            self.assertEqual(result["verdict"],"PASS")
            checked.assert_called_once()

    def test_artifact_read_only_stage_and_checkpoint(self):
        import hashlib
        from test_artifact_handoff import Client
        data=b"reviewed artifact fixture"
        sha=hashlib.sha256(data).hexdigest()
        m={**self.manifest,"stages":[{"id":"copy","kind":"artifact-handoff",
             "project":"user-1001","expected_commit":HEAD,"artifact_id":"a"*32,
             "size":len(data),"sha256":sha}]}
        class Reader(Client):
            allow_mutations=False
            def host_status(self):
                return {**super().host_status(),"commit":HEAD}
        plan,_=compile_pipeline(m)
        self.assertTrue(plan["requires_mcp"])
        self.assertFalse(plan["requires_mcp_mutations"])
        directory=self.root/"copy"
        with self.assertRaises(ValueError):
            run_pipeline(m,plan["plan_sha256"],directory)
        client=Reader(data)
        result=run_pipeline(m,plan["plan_sha256"],directory,client=client)
        self.assertEqual(result["verdict"],"PASS")
        path=directory/"copy"/("a"*32+".bin")
        self.assertEqual(path.read_bytes(),data)
        self.assertEqual(inspect_pipeline(directory,plan["plan_sha256"])["verdict"],"RECORDED_COMPLETE")
        path.write_bytes(b"x"*len(data))
        with self.assertRaises(ValueError):
            inspect_pipeline(directory,plan["plan_sha256"])

    def test_artifact_wrong_build_refuses_before_copy(self):
        import hashlib
        from test_artifact_handoff import Client
        data=b"fixture"
        m={**self.manifest,"stages":[{"id":"copy","kind":"artifact-handoff",
             "project":"user-1001","expected_commit":HEAD,"artifact_id":"a"*32,
             "size":len(data),"sha256":hashlib.sha256(data).hexdigest()}]}
        client=Client(data)
        plan,_=compile_pipeline(m)
        result=run_pipeline(m,plan["plan_sha256"],self.root/"bad",client=client)
        self.assertEqual(result["verdict"],"REVIEW_REQUIRED")
        self.assertEqual(client.calls,[])
        self.assertFalse((self.root/"bad/copy"/("a"*32+".bin")).exists())

    def test_lifecycle_pipeline_terminal_review_receipt(self):
        m={**self.manifest,"stages":[{"id":"review","kind":"lifecycle-review",
             "action":"retirement","project":"user-1001","build_from":None,
             "installed_commit":None,"issue":None,"original":None}]}
        plan,_=compile_pipeline(m)
        directory=self.root/"native-review"
        def review(root,commit,output,**kwargs):
            from bob_workspace import file_record
            output.mkdir()
            value={"scope":"LOCAL_LIFECYCLE_REVIEW","approval_granted":False,
                   "verdict":"PLAN_READY_FOR_EXPLICIT_REVIEW"}
            write_json(output/"review.json",value)
            return {**value,"receipt_sha256":file_record(output/"review.json")["sha256"]}
        with patch("bob_pipeline.lifecycle_review",side_effect=review) as adapter:
            result=run_pipeline(m,plan["plan_sha256"],directory)
            adapter.assert_called_once()
        self.assertEqual(result["verdict"],"REVIEW_REQUIRED")
        self.assertEqual(result["stages"][0]["verdict"],"PLAN_READY_FOR_EXPLICIT_REVIEW")
        report=inspect_pipeline(directory,plan["plan_sha256"])
        self.assertEqual(report["verdict"],"REVIEW_REQUIRED")
        self.assertEqual(report["stages"][0]["lifecycle_execution"]["state"],"NO_RECORDED_EXECUTION")
        output=directory/"review/apply"
        output.mkdir()
        self.assertEqual(inspect_pipeline(directory,plan["plan_sha256"])["stages"][0]
                         ["lifecycle_execution"]["state"],"ORIGINAL_OUTCOME_UNVERIFIED")
        from bob_workspace import file_record
        intent={"action":"retirement","project":"user-1001","source_commit":HEAD,
                "receipt_sha256":file_record(directory/"review/review.json")["sha256"]}
        write_json(output/"intent.json",intent)
        log=output/"apply.log"
        log.write_text("recorded fixture output")
        applied={"scope":"LOCAL_LIFECYCLE_EXECUTION","action":"retirement","project":"user-1001",
                 "apply":{"log":str(log),"verdict":"PASS","exit_code":0},"verdict":"PASS",
                 "verify":{"verdict":"PASS","checks":{"fixture":True}}}
        write_json(output/"index.json",applied)
        report=inspect_pipeline(directory,plan["plan_sha256"])
        self.assertEqual(report["verdict"],"REVIEW_REQUIRED")
        execution=report["stages"][0]["lifecycle_execution"]
        self.assertEqual(execution["verdict"],"PASS")
        self.assertEqual(execution["scope"],"RECORDED_LOCAL_EXECUTION_NOT_LIVE_PROOF")
        self.assertFalse(report["safe_to_retry_unknown"])
        (output/"index.json").unlink()
        write_json(output/"index.json",{**applied,"project":"user-9999"})
        with self.assertRaises(ValueError):
            inspect_pipeline(directory,plan["plan_sha256"])
        (output/"index.json").unlink()
        write_json(output/"index.json",applied)
        (directory/"review/review.json").write_text("{}")
        with self.assertRaises(ValueError):
            inspect_pipeline(directory,plan["plan_sha256"])
        m["stages"].append({"id":"after","kind":"native-lane-plan","lane":"scoped"})
        with self.assertRaises(ValueError):
            compile_pipeline(m)

    def test_native_lane_is_plan_only(self):
        m={**self.manifest,"stages":[{"id":"lane","kind":"native-lane-plan","lane":"scoped"}]}
        plan,_=compile_pipeline(m)
        result=run_pipeline(m,plan["plan_sha256"],self.root/"run")
        self.assertEqual(result["stages"][0]["verdict"],"PLAN_ONLY")
        self.assertEqual(inspect_pipeline(self.root/"run",plan["plan_sha256"])["verdict"],"RECORDED_COMPLETE")
