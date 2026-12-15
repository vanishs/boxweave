"""Offline tests for typed BOB lifecycle review and explicit dispatch."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bob_lifecycle as lifecycle
from bob_workspace import file_record, write_json

PROJECT = "user-1001"
COMMIT = "1" * 40
HOST = "2" * 64
NATIVE_HOST = "6" * 64
REVIEW = "3" * 64
SNAPSHOT = "4" * 64


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        host = patch("bob_lifecycle.local_host_digests",return_value=(HOST,NATIVE_HOST))
        host.start()
        self.addCleanup(host.stop)
        self.root = self.base / "source"
        self.root.mkdir()
        self.binary = self.base / "candidate"
        self.binary.write_bytes(b"candidate")
        self.sha = file_record(self.binary)["sha256"]
        self.wrapper = self.root / "install.sh"
        self.wrapper.write_text("fixture")
        self.bound = {"source":{"root":str(self.root),"commit":COMMIT,"tree":"5"*40},
                      "action":"install","project":PROJECT,"binary":file_record(self.binary),
                      "wrapper":file_record(self.wrapper)}
        self.install_text = "\n".join([
            "operation=fresh install", "project="+PROJECT, "binary_sha256="+self.sha,
            "host_machine_id_sha256="+HOST, "scoped_fresh_review_sha256="+REVIEW,
            "Reviewed scoped native preparation: "+json.dumps({
                "Project":PROJECT,"HostSHA256":NATIVE_HOST,"ReviewSHA256":REVIEW,
                "Mode":"SCOPED_PEER_FRESH_V2"}),
            "PLAN_ONLY: no persistent host changes (review exact candidate)"])+"\n"
        self.retirement = {"ready":True,"blockers":[],"project":PROJECT,"scope":"full",
                           "snapshot_action":"full","mode":"SCOPED_PEER_FRESH_V2",
                           "binary":{"sha256":self.sha},"incus_instances":[],
                           "sqlite":{"boxes":[],"unresolved_operations":0},
                           "host_machine_id_sha256":HOST,"review_sha256":REVIEW,
                           "snapshot_sha256":SNAPSHOT}

    def plan(self, text=None):
        directory = self.base / "review"
        def native(root, commit, target, **options):
            target.mkdir()
            (target/"plan.log").write_text(self.install_text if text is None else text)
            return {"verdict":"PLAN_RETURNED_REVIEW_REQUIRED"}
        with patch("bob_lifecycle.binding",return_value=self.bound), patch("bob_lifecycle.plan",side_effect=native):
            result = lifecycle.review(self.root,COMMIT,directory,action="install",project=PROJECT,
                                      candidate=self.binary,candidate_sha=self.sha)
        return directory,result

    def apply(self, directory, result, **options):
        return lifecycle.apply(self.root,COMMIT,directory,receipt_sha=result["receipt_sha256"],
                               action=options.pop("action","install"),
                               project=options.pop("project",PROJECT),**options)

    def test_native_formats_and_distinct_argv(self):
        native = lifecycle.native_review("install",self.install_text,PROJECT,self.sha)
        argv = lifecycle.apply_argv(self.bound,native)
        self.assertEqual(argv[:4],["sh",str(self.wrapper),"--fresh","--apply"])
        self.assertIn(REVIEW,argv)
        native = lifecycle.native_review("retirement",json.dumps(self.retirement),PROJECT,self.sha)
        argv = lifecycle.apply_argv({**self.bound,"action":"retirement"},native)
        self.assertIn("--approve-local",argv)
        self.assertEqual(argv[-2:],["--expect-snapshot-sha256",SNAPSHOT])

    def drain_fixture(self):
        box="73b18cd7-b7fd-4e93-afd9-a0e4afc5a57d"
        scope={"boxes":[{"uuid":box,"incarnation":box,"create_proof":True,"binding_state":"PINNED"}],
               "peers":[],"forwards":[],"retired":[],"power":{box:"Stopped"},
               "reviewed_updates":[{"id":"a"*32,"box_uuid":box,"proof":"b"*64,"typed_local":True}]}
        plan={"schema":1,"mode":lifecycle.DRAIN_MODE,"project":PROJECT,"scope":"full",
              "host_machine_id_sha256":HOST,"retention":"retain","ready":True,"blockers":[],
              "capture":{"blockers":[],"immutable":{"installed":self.sha},"witness":{"ledger":"c"*64},
                         "scope":scope},
              "steps":[{"action":"box_stop","box":box},{"action":"box_delete","box":box}]}
        plan["review_sha256"]=lifecycle.sha(b"boxweave-scoped-normal-drain-v1\n"+lifecycle.canonical(plan))
        snapshot=lifecycle.sha(b"boxweave-local-lifecycle-snapshot-v1\n"+lifecycle.canonical({
            "host":HOST,"project":PROJECT,"action":"full","snapshot":plan,"evidence":None}))
        return plan,{**plan,"snapshot_action":"full","snapshot_sha256":snapshot}

    def test_normal_drain_binds_actual_plan_and_separate_handoff(self):
        from copy import deepcopy
        plan,view=self.drain_fixture()
        native=lifecycle.native_review("retirement",json.dumps(view),PROJECT,self.sha)
        bound={**self.bound,"action":"retirement"}
        self.assertEqual(native["drain_plan"],plan)
        self.assertIn(view["snapshot_sha256"],lifecycle.apply_argv(bound,native))
        for change in ({"ready":False},{"offline_entry":True},{"blockers":["DRAIN_UNSETTLED_ORIGINALS"]},
                       {"snapshot_sha256":"0"*64},{"steps":[]},{"host_machine_id_sha256":"9"*64}):
            with self.assertRaises(ValueError):
                lifecycle.native_review("retirement",json.dumps({**view,**change}),PROJECT,self.sha)
        archive=self.base/"retired-fixture"
        archive.mkdir()
        actor="1"*32
        drain={"schema":1,"phase":"DRAINED","project":PROJECT,"binary_sha256":self.sha,
               "review_sha256":native["review"],"approved_plan":plan,"actor":{"id":actor},
               "steps":[{**step,"key":"scoped-drain-"+actor+"-"+str(i)} for i,step in enumerate(plan["steps"])],
               "index":2,"completed":[{"id":"2"*32},{"id":"3"*32}]}
        drain_path=archive/"drain-receipt.json"
        plan_path=archive/"review.json"
        def record(path,cap):
            return file_record(path,cap)
        def write_records(d):
            drain_path.write_text(json.dumps(d))
            final={"mode":"SCOPED_PEER_FRESH_V2","project":PROJECT,"scope":"full",
                   "ready":True,"blockers":[],"host_machine_id_sha256":HOST,
                   "drain_approved_review":native["review"],"drain_receipt":record(drain_path,1024*1024),
                   "binary":{"sha256":self.sha}}
            final["review_sha256"]=lifecycle.sha(lifecycle.canonical({k:v for k,v in final.items() if k!="ready"}))
            plan_path.write_text(json.dumps(final))
            return {"approved_review_sha256":final["review_sha256"]}
        with patch("bob_lifecycle.scoped_private_dir"),patch("bob_lifecycle.scoped_private_file",side_effect=record):
            outcome=write_records(drain)
            self.assertNotEqual(outcome["approved_review_sha256"],native["review"])
            self.assertTrue(lifecycle.drain_archive_matches(archive,outcome,native,bound))
            for change in ({"phase":"DRAINING"},{"index":1},{"review_sha256":"0"*64},
                           {"completed":[{"id":"2"*32},{"id":"2"*32}]}):
                self.assertFalse(lifecycle.drain_archive_matches(archive,write_records({**drain,**change}),native,bound))
            outcome=write_records(drain)
            changed=deepcopy(drain)
            changed["approved_plan"]["steps"]=[]
            drain_path.write_text(json.dumps(changed))
            self.assertFalse(lifecycle.drain_archive_matches(archive,outcome,native,bound))

    def test_upgrade_exact_predecessor_and_target(self):
        installed = {"path":"/usr/local/bin/boxweave","sha256":"7"*64,"size":123}
        bound = {**self.bound,"action":"upgrade","installed":installed,"installed_commit":"8"*40}
        native = {"schema":1,"baseline":"scoped-v2-schema10-endpoint-forward-v1","project":PROJECT,
                  "review_sha256":REVIEW,"ready":True,"blockers":[],"transition":"FORWARD",
                  "source":{"sha256":installed["sha256"],"build":{"commit":bound["installed_commit"],"forward_baseline":"scoped-v2-schema10-endpoint-forward-v1","state_schema":10}},
                  "target":{"sha256":self.sha,"build":{"commit":COMMIT,"forward_baseline":"scoped-v2-schema10-endpoint-forward-v1","state_schema":10}}}
        def text(value):
            return ("operation=forward upgrade\nproject="+PROJECT+"\nbinary_sha256="+self.sha+
                    "\nhost_machine_id_sha256="+HOST+"\n"+json.dumps(value)+
                    "\nupgrade_review_sha256="+REVIEW+"\nPLAN_ONLY: no persistent host changes\n")
        parsed=lifecycle.parse_bound_plan(bound,text(native))
        self.assertIn("--upgrade-review-sha256",lifecycle.apply_argv(bound,parsed))
        for change in ({"ready":False},{"transition":"EXACT_NOOP"},{"blockers":["blocked"]},
                       {"source":native["target"]},{"target":native["source"]}):
            with self.assertRaises(ValueError):
                lifecycle.parse_bound_plan(bound,text({**native,**change}))

    def test_project_repair_requires_repairable_drift(self):
        native={"project":PROJECT,"state":"DRIFT","repairable":True,"review_sha256":REVIEW,
                "settings":[{"key":"restricted.snapshots","actual":"","expected":"allow","repairable":True}]}
        parsed=lifecycle.native_review("project-repair",json.dumps(native),PROJECT,self.sha)
        argv=lifecycle.apply_argv({**self.bound,"action":"project-repair"},parsed)
        self.assertEqual(argv[1:4],["recover","--project-repair","--apply"])
        for change in ({"state":"MATCH"},{"repairable":False},{"settings":[]},
                       {"settings":[{**native["settings"][0],"repairable":False}]}):
            with self.assertRaises(ValueError):
                lifecycle.native_review("project-repair",json.dumps({**native,**change}),PROJECT,self.sha)

    def issue_fixture(self):
        now=1_000_000_000_000
        issue="d1-"+"7"*64
        original="8"*32
        bound={**self.bound,"action":"recover-issue","issue":issue,"original":original}
        value={"version":2,"mode":"SCOPED_V2","scope":PROJECT,"issue_id":issue,
               "original_id":original,"original_state":"UNKNOWN","status":"REVIEW_READY",
               "can_repair":True,"apply_available":True,"observer_uid":0,"native_retried":False,
               "leaf":lifecycle.RECOVERY_LEAVES[0],"issue":{"id":issue,"original_id":original},
               "witness":{"original_id":original},"issued_ns":now-1,"expires_ns":now-1+120_000_000_000,
               "installation_sha256":HOST,"original_sha256":"7"*64,"ledger_sha256":"8"*64,
               "review_sha256":REVIEW}
        return now,bound,value

    def test_doctor_issue_lookup_is_exact_and_read_only(self):
        from copy import deepcopy
        now,bound,plan=self.issue_fixture()
        original=bound["original"]
        issue=bound["issue"]
        report={"diagnostic":{"version":1,"scope":PROJECT,"database":{"state":"OBSERVED"},
                              "ledger":{"active_truncated":False,"active_operations":[
                                  {"original_id":original,"state":"UNKNOWN","claim_protection":"RETAINED"}]},
                              "issues":[{"id":issue,"original_id":original,"classification":"UNVERIFIED",
                                         "repairability":"HOST_REVIEW_REQUIRED"}]}}
        self.assertEqual(lifecycle.doctor_issue_for_original(report,PROJECT,original),issue)
        for modify in (
            lambda d:d.update(scope="user-99"),
            lambda d:d["database"].update(state="UNVERIFIED"),
            lambda d:d["ledger"].update(active_truncated=True),
            lambda d:d["ledger"]["active_operations"][0].update(claim_protection="REVIEWED_RELEASED"),
            lambda d:d["issues"][0].update(classification="HISTORICAL"),
            lambda d:d["issues"].append({**d["issues"][0],"id":"d1-"+"a"*64}),
            lambda d:d["issues"][0].update(original_id="a"*32),
        ):
            bad=deepcopy(report)
            modify(bad["diagnostic"])
            with self.assertRaises(ValueError):
                lifecycle.doctor_issue_for_original(bad,PROJECT,original)
        def observe(root,argv,directory,name):
            if name=="doctor":
                return {"exit_code":1,"verdict":"REVIEW_REQUIRED"},report
            self.assertIn(issue,argv)
            (directory/"plan.stdout.json").write_text(json.dumps(plan))
            return {"exit_code":0,"verdict":"OBSERVED"},plan
        def bind(*args,**kwargs):
            return {**bound,"issue":None} if kwargs.get("discover_issue") else bound
        with patch("bob_lifecycle.binding",side_effect=bind),patch(
                "bob_lifecycle.observed_json",side_effect=observe) as native,patch(
                "bob_lifecycle.time.time_ns",return_value=now),patch("bob_lifecycle.invoke") as dispatch:
            result=lifecycle.review(self.root,COMMIT,self.base/"discovery",action="recover-issue",
                                    project=PROJECT,original=original)
            self.assertEqual(result["verdict"],"PLAN_READY_FOR_EXPLICIT_REVIEW")
            self.assertEqual(result["binding"]["issue"],issue)
            self.assertFalse(result["approval_granted"])
            self.assertEqual(native.call_count,2)
            dispatch.assert_not_called()

    def test_issue_review_exact_original_and_expiry(self):
        now,bound,value=self.issue_fixture()
        parsed=lifecycle.issue_review(json.dumps(value),bound,now_ns=now)
        self.assertEqual(parsed["review"],REVIEW)
        for change in ({"original_id":"9"*32},{"status":"BLOCKED_UNPROVEN"},
                       {"apply_available":False},{"observer_uid":1001},{"native_retried":True},
                       {"leaf":"OTHER"},{"expires_ns":now},{"scope":"user-99"}):
            with self.assertRaises(ValueError):
                lifecycle.issue_review(json.dumps({**value,**change}),bound,now_ns=now)
        with self.assertRaises(ValueError):
            lifecycle.issue_review(json.dumps(value),bound,now_ns=value["expires_ns"])
        with self.assertRaises(ValueError):
            lifecycle.apply_argv(bound,parsed)
        argv=lifecycle.apply_argv(bound,parsed,reviewer="fixture",recovery_key="fixture-recovery-0001")
        self.assertEqual(argv[1:4],["recover","--apply","--issue"])
        self.assertIn(bound["issue"],argv)

    def test_issue_postcheck_does_not_equate_release_with_settlement(self):
        _,bound,_=self.issue_fixture()
        directory=self.base/"verify"
        directory.mkdir()
        value={"review_sha256":REVIEW,"native_retried":False,
               "native_postcheck":"NOT_REPROBED_AFTER_LEDGER_COMMIT",
               "recovery":{"original_operation_id":bound["original"],"disposition":"UPDATE_CLAIM_RELEASED",
                           "operation":{"operation_id":"9"*32,"state":"SUCCEEDED"}},
               "postcheck":{"state":"DURABLE_ORIGINAL_POSTSTATE_VERIFIED",
                            "original_state":"UNKNOWN","original_protection":"REVIEWED_RELEASED"}}
        path=directory/"apply.log"
        path.write_text(json.dumps(value))
        record=file_record
        def observed(path,*args,**kwargs):
            return bound["binary"] if path==lifecycle.INSTALLED else record(path,*args,**kwargs)
        with patch("bob_lifecycle.file_record",side_effect=observed):
            result=lifecycle.verify(self.root,bound,{"review":REVIEW,"leaf":lifecycle.RECOVERY_LEAVES[1]},directory)
            self.assertEqual(result["verdict"],"DURABLE_REVIEW_VERIFIED")
            self.assertEqual(result["next_check"],"INDEPENDENT_ORIGINAL_OPERATION_AND_ACTIVITY")
            self.assertEqual(lifecycle.verify(self.root,bound,{"review":REVIEW,"leaf":lifecycle.RECOVERY_LEAVES[0]},directory)["verdict"],"REVIEW_REQUIRED")

    def test_local_closure_requires_its_exact_durable_receipt(self):
        now,bound,value=self.issue_fixture()
        leaf="LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY"
        value["leaf"]=leaf
        native=lifecycle.issue_review(json.dumps(value),bound,now_ns=now)
        self.assertEqual(native["leaf"],leaf)
        directory=self.base/"local-closure"
        directory.mkdir()
        path=directory/"apply.log"
        result={"review_sha256":REVIEW,"native_retried":False,
                "native_postcheck":"NOT_REPROBED_AFTER_LEDGER_COMMIT",
                "recovery":{"original_operation_id":bound["original"],"disposition":"LOCAL_CLAIM_CLOSED",
                            "operation":{"operation_id":"9"*32,"state":"SUCCEEDED"}},
                "postcheck":{"state":"DURABLE_ORIGINAL_POSTSTATE_VERIFIED",
                             "original_state":"UNKNOWN","original_protection":"REVIEWED_RELEASED"}}
        with patch("bob_lifecycle.INSTALLED",self.binary):
            path.write_text(json.dumps(result))
            actual=lifecycle.verify(self.root,bound,native,directory)
            self.assertEqual(actual["verdict"],"DURABLE_REVIEW_VERIFIED")
            self.assertEqual(actual["next_check"],"INDEPENDENT_ORIGINAL_OPERATION_AND_ACTIVITY")
            from copy import deepcopy
            for key, change in (
                ("recovery", {"disposition":"UPDATE_CLAIM_RELEASED"}),
                ("recovery", {"disposition":"SETTLED"}),
                ("recovery", {"original_operation_id":"0"*32}),
                ("recovery", {"operation":{"operation_id":bound["original"],"state":"SUCCEEDED"}}),
                ("postcheck", {"original_state":"SUCCEEDED"}),
                ("postcheck", {"original_protection":"RETAINED"}),
            ):
                bad=deepcopy(result)
                bad[key].update(change)
                path.write_text(json.dumps(bad))
                self.assertEqual(lifecycle.verify(self.root,bound,native,directory)["verdict"],"REVIEW_REQUIRED")
            path.write_text(json.dumps({**result,"native_retried":True}))
            self.assertEqual(lifecycle.verify(self.root,bound,native,directory)["verdict"],"REVIEW_REQUIRED")

    def test_issue_apply_passes_exact_stdin_and_keeps_distinct_result(self):
        now,bound,value=self.issue_fixture()
        directory=self.base/"issue"
        directory.mkdir()
        (directory/"native").mkdir()
        original=json.dumps(value,indent=2)+"\n"
        path=directory/"native/plan.stdout.json"
        path.write_text(original)
        receipt={"scope":"LOCAL_LIFECYCLE_REVIEW","verdict":"PLAN_READY_FOR_EXPLICIT_REVIEW",
                 "approval_granted":False,"binding":bound,"native_plan":file_record(path)}
        write_json(directory/"review.json",receipt)
        sha=file_record(directory/"review.json")["sha256"]
        with patch("bob_lifecycle.binding",return_value=bound),patch("bob_lifecycle.time.time_ns",return_value=now),patch(
                "bob_lifecycle.invoke",return_value={"verdict":"PASS","exit_code":0}) as run,patch(
                "bob_lifecycle.verify",return_value={"verdict":"DURABLE_REVIEW_VERIFIED"}) as verify:
            options=dict(receipt_sha=sha,action="recover-issue",project=PROJECT,
                         reviewer="fixture",recovery_key="fixture-recovery-0001")
            with self.assertRaises(ValueError):
                lifecycle.apply(self.root,COMMIT,directory,**options)
            run.assert_not_called()
            result=lifecycle.apply(self.root,COMMIT,directory,approve_local=True,**options)
            self.assertEqual(result["verdict"],"DURABLE_REVIEW_VERIFIED")
            self.assertEqual(run.call_args.kwargs["input_bytes"],original.encode())
            verify.assert_called_once()
            with self.assertRaises(FileExistsError):
                lifecycle.apply(self.root,COMMIT,directory,approve_local=True,**options)
            run.assert_called_once()

    def test_simulated_recovery_flow_through_real_subprocess(self):
        """Synthetic end-to-end adapter test; never dispatch an installed native action."""
        import sys
        from bob_workspace import invoke as child_invoke
        now,bound,plan_value=self.issue_fixture()
        directory=self.base/"simulated-review"
        payload=json.dumps(plan_value,indent=2)+"\n"
        simulated={"review_sha256":REVIEW,"native_retried":False,
                   "native_postcheck":"NOT_REPROBED_AFTER_LEDGER_COMMIT",
                   "recovery":{"original_operation_id":bound["original"],"disposition":"SETTLED",
                               "operation":{"operation_id":"9"*32,"state":"SUCCEEDED"}},
                   "postcheck":{"state":"DURABLE_ORIGINAL_POSTSTATE_VERIFIED",
                                "original_state":"SUCCEEDED","original_protection":"NOT_UNKNOWN"}}
        # Only ordinary temporary files, separate from every installed path.
        fixture=self.base/"synthetic-state.json"
        fixture.write_text(json.dumps({"state":"UNKNOWN"}))
        def fixture_plan(root,argv,output,name):
            self.assertEqual(argv[0],str(self.binary))
            (output/(name+".stdout.json")).write_text(payload)
            return {"verdict":"OBSERVED"},plan_value
        def fixture_dispatch(root,argv,log,**kwargs):
            self.assertEqual(argv[0],str(self.binary))
            # Never execute the proposed native argv. The child validates the
            # byte transport and changes only this toy JSON fixture.
            program=("import json,sys,pathlib; "
                     "assert sys.stdin.buffer.read()==bytes.fromhex(sys.argv[1]); "
                     "p=pathlib.Path(sys.argv[2]); "
                     "assert json.loads(p.read_text())=={'state':'UNKNOWN'}; "
                     "p.write_text(json.dumps({'state':'SUCCEEDED'})); "
                     "print(sys.argv[3])")
            return child_invoke(root,[sys.executable,"-I","-B","-c",program,
                                      payload.encode().hex(),str(fixture),json.dumps(simulated)],
                                log,timeout=5,input_bytes=kwargs["input_bytes"])
        with patch("bob_lifecycle.INSTALLED",self.binary),patch(
                "bob_lifecycle.binding",return_value=bound),patch(
                "bob_lifecycle.time.time_ns",return_value=now),patch(
                "bob_lifecycle.observed_json",side_effect=fixture_plan),patch(
                "bob_lifecycle.invoke",side_effect=fixture_dispatch) as dispatch:
            review=lifecycle.review(self.root,COMMIT,directory,action="recover-issue",
                                    project=PROJECT,issue=bound["issue"],original=bound["original"])
            self.assertEqual(review["verdict"],"PLAN_READY_FOR_EXPLICIT_REVIEW")
            self.assertFalse(review["approval_granted"])
            self.assertEqual(json.loads(fixture.read_text()),{"state":"UNKNOWN"})
            self.assertEqual(lifecycle.inspect(directory)["verdict"],"NOT_DISPATCHED")
            opts=dict(receipt_sha=review["receipt_sha256"],action="recover-issue",project=PROJECT,
                      reviewer="fixture",recovery_key="fixture-recovery-0001")
            with self.assertRaises(ValueError):
                lifecycle.apply(self.root,COMMIT,directory,**opts)
            dispatch.assert_not_called()
            result=lifecycle.apply(self.root,COMMIT,directory,approve_local=True,**opts)
            self.assertEqual(result["apply"]["exit_code"],0)
            self.assertEqual(result["verdict"],"DURABLE_REVIEW_VERIFIED")
            self.assertTrue(all(result["verify"]["checks"].values()))
            self.assertEqual(json.loads(fixture.read_text()),{"state":"SUCCEEDED"})
            self.assertEqual(lifecycle.inspect(directory),result)
            self.assertEqual(result["verify"]["next_check"],"INDEPENDENT_ORIGINAL_OPERATION_AND_ACTIVITY")
            with self.assertRaises(FileExistsError):
                lifecycle.apply(self.root,COMMIT,directory,approve_local=True,**opts)
            dispatch.assert_called_once()

    def test_refused_or_wrong_native_plan(self):
        for change in ({"ready":False},{"blockers":["BLOCKED"]},{"project":"user-99"},
                       {"incus_instances":["foreign"]},{"sqlite":{"boxes":["owned"],"unresolved_operations":0}},
                       {"snapshot_action":"resume"}):
            with self.assertRaises(ValueError):
                lifecycle.native_review("retirement",json.dumps({**self.retirement,**change}),PROJECT,self.sha)
        for text in (self.install_text.replace("fresh install","forward upgrade"),
                     self.install_text+"project="+PROJECT+"\n",
                     self.install_text.replace("PLAN_ONLY:","OTHER:"),
                     self.install_text.replace(NATIVE_HOST,HOST)):
            with self.assertRaises(ValueError):
                lifecycle.native_review("install",text,PROJECT,self.sha)

    def test_review_no_approval_no_effect_and_explicit_apply(self):
        directory,result = self.plan()
        self.assertFalse(result["approval_granted"])
        self.assertEqual(lifecycle.inspect(directory)["verdict"],"NOT_DISPATCHED")
        with patch("bob_lifecycle.binding",return_value=self.bound),patch("bob_lifecycle.invoke",
                     return_value={"verdict":"PASS","exit_code":0}) as invoke,patch(
                     "bob_lifecycle.verify",return_value={"verdict":"PASS","checks":{"example":True}}):
            with self.assertRaises(ValueError):
                self.apply(directory,result)
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True,project="user-99")
            invoke.assert_not_called()
            applied = self.apply(directory,result,approve_local=True)
            self.assertEqual(applied["verdict"],"PASS")
            self.assertEqual(lifecycle.inspect(directory),applied)
            with self.assertRaises(FileExistsError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_called_once()

    def test_changed_plan_or_binding_no_dispatch(self):
        directory,result = self.plan()
        with patch("bob_lifecycle.invoke") as invoke,patch(
                    "bob_lifecycle.binding",return_value={**self.bound,"project":"user-99"}):
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_not_called()
        (directory/"native/plan.log").write_text("changed")
        with patch("bob_lifecycle.binding",return_value=self.bound),patch("bob_lifecycle.invoke") as invoke:
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_not_called()

    def test_native_failure_and_interruption_no_replay(self):
        directory,result = self.plan()
        with patch("bob_lifecycle.binding",return_value=self.bound),patch(
                    "bob_lifecycle.invoke",return_value={"verdict":"TIMEOUT","exit_code":None}) as invoke,patch(
                    "bob_lifecycle.verify") as verify:
            applied=self.apply(directory,result,approve_local=True)
            self.assertEqual(applied["verdict"],"REVIEW_REQUIRED")
            verify.assert_not_called()
            with self.assertRaises(FileExistsError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_called_once()
        (directory/"apply/index.json").unlink()
        self.assertEqual(lifecycle.inspect(directory)["verdict"],"ORIGINAL_OUTCOME_UNVERIFIED")

    def test_unready_review_is_not_dispatchable(self):
        directory,result=self.plan(self.install_text.replace("fresh install","forward upgrade"))
        self.assertEqual(result["verdict"],"NATIVE_PLAN_NOT_APPLICABLE")
        with patch("bob_lifecycle.invoke") as invoke:
            with self.assertRaises(ValueError):
                self.apply(directory,result,approve_local=True)
            invoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
