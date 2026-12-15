"""Receipt composition tests with temporary files and read-only/mock clients.

No test in this module invokes an installed native effect or issues credentials.
"""
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bob_unknown_lab as lab
from bob_workspace import file_record, write_json

PROJECT="user-1001"
ACTOR="a"*32
CREATE="b"*32
ORIGINAL="c"*32
RECOVERY="d"*32
WORK="e"*32
TRACK="f"*32
COMMIT="1"*40
DIGEST="2"*64
BOX="11111111-1111-4111-8111-111111111111"
ENROLLED="3"*64
REVIEW="4"*64


class LabTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.root=self.base/"source";self.root.mkdir()
        self.bound={"source":{"root":str(self.root),"commit":COMMIT,"tree":"5"*40},
                    "project":PROJECT,"binary":{"path":"/fixture/binary","sha256":DIGEST,"size":10}}
        p=patch("bob_unknown_lab.binding",return_value=self.bound)
        p.start();self.addCleanup(p.stop)
        self.enroll={"kind":"enroll","actor":ACTOR}
        self.inject={"kind":"inject","actor":ACTOR,"box":BOX,"create":CREATE,
                     "enrollment_sha256":ENROLLED,"action":"box_start","reason":"TEST_DEV",
                     "key":"unknown-lab-inject-"+CREATE}

    def native(self,request):
        return {"Version":1,"Entry":lab.ENTRIES[request["kind"]],"Identity":{"Binary":DIGEST},
                "Scope":{"Project":PROJECT,"ActorID":ACTOR,"TokenID":ACTOR,
                         "BoxUUID":request.get("box",""),"CreateID":request.get("create",""),
                         "EnrolledNS":time.time_ns()-1000 if request["kind"]=="inject" else 0,
                         "EnrollmentSHA256":request.get("enrollment_sha256",""),
                         "LedgerSHA256":"6"*64},
                "NativeSHA256":"7"*64,"Action":request.get("action",""),
                "KeySHA256":lab.sha_text(request["key"]) if "key" in request else "",
                "Reason":request.get("reason",""),"IssuedNS":time.time_ns()-1000,"ReviewSHA256":REVIEW}

    def plan(self,request,directory):
        value=self.native(request)
        def observe(root,argv,directory,name):
            self.assertEqual(argv[1:3],[lab.ENTRIES[request["kind"]],"--plan"])
            write_json(directory/(name+".stdout.json"),value)
            return {"verdict":"OBSERVED","exit_code":0},value
        with patch("bob_unknown_lab.observed_json",side_effect=observe):
            result=lab.make_plan(self.bound,request,directory)
        self.assertFalse(result["approval_granted"])
        return result,value

    def test_native_plan_and_exact_apply(self):
        directory=self.base/"review"
        result,native=self.plan(self.inject,directory)
        self.assertEqual(result["verdict"],"PLAN_READY_FOR_EXPLICIT_REVIEW")
        sha=result["receipt_sha256"]
        operation={"operation_id":ORIGINAL,"tracking_id":TRACK,"state":"UNKNOWN",
                   "action":"box_start","box_uuid":BOX,"error_class":"SYNTHETIC_UNKNOWN_NO_DISPATCH"}
        value={"verdict":"SYNTHETIC_UNKNOWN_RECORDED","operation":operation,
               "review_sha256":REVIEW,"native_dispatched":False}
        def invoke(root,argv,log,**kwargs):
            self.assertEqual(argv[1:3],["lab-unknown-developer","--apply"])
            self.assertIn("--approve-local",argv)
            self.assertEqual(json.loads(kwargs["input_bytes"]),native)
            write_json(log,value)
            return {"verdict":"PASS","exit_code":0}
        with patch("bob_unknown_lab.invoke",side_effect=invoke) as dispatch:
            with self.assertRaises(ValueError):
                lab.apply_plan(directory,sha)
            dispatch.assert_not_called()
            with self.assertRaises(ValueError):
                lab.apply_plan(directory,"0"*64,approve_local=True)
            dispatch.assert_not_called()
            actual=lab.apply_plan(directory,sha,approve_local=True)
            self.assertEqual(actual["original"],ORIGINAL)
            self.assertEqual(actual["verdict"],"DURABLE_LAB_RESULT_RECORDED")
            self.assertEqual(lab.applied_receipt(directory,sha)[3],value)
            with self.assertRaises(FileExistsError):
                lab.apply_plan(directory,sha,approve_local=True)
            dispatch.assert_called_once()
        with patch("bob_unknown_lab.recovery_review",return_value={"verdict":"PLAN_READY_FOR_EXPLICIT_REVIEW"}) as recover:
            lab.recover_plan(directory,sha,self.base/"recover")
            self.assertEqual(recover.call_args.kwargs["original"],ORIGINAL)
            self.assertNotIn("issue",recover.call_args.kwargs)

    def test_exact_native_binding_and_source(self):
        from copy import deepcopy
        value=self.native(self.inject)
        for mutate in (
            lambda v:v.update(Entry="lab-unknown-inject"),
            lambda v:v["Scope"].update(ActorID="0"*32),
            lambda v:v["Scope"].update(CreateID="0"*32),
            lambda v:v["Scope"].update(EnrollmentSHA256="0"*64),
            lambda v:v.update(Reason="CHANGED"),
            lambda v:v.update(KeySHA256="0"*64),
            lambda v:v["Identity"].update(Binary="0"*64),
        ):
            bad=deepcopy(value);mutate(bad)
            with self.assertRaises(ValueError):
                lab.validate_native(bad,self.bound,self.inject)

    def test_fixture_create_and_injection_receipt_chain(self):
        native=self.native(self.enroll)
        client=SimpleNamespace(allow_mutations=True)
        client.host_status=lambda:{"commit":COMMIT,"schema_version":10,"native":{"project":PROJECT},
                                   "ready":True,"mcp_ready":True}
        calls=[]
        def call(tool,args):
            calls.append((tool,args))
            if tool=="box_create":
                self.assertEqual(args["name"],"bw-unknown-fixture-a")
                self.assertFalse(args["start"])
                return SimpleNamespace(structured={"operation_id":CREATE})
            if tool=="box_get":
                return SimpleNamespace(structured={"box":{"box_id":BOX,"name":"bw-unknown-fixture-a","native_state":"Stopped"}})
            raise AssertionError(tool)
        client.call=call
        client.poll_operation=lambda oid,seconds:{"operation_id":oid,"tracking_id":TRACK,
            "action":"box_create","state":"SUCCEEDED","box_uuid":BOX,"native_operation_id":"native-create"}
        with patch("bob_unknown_lab.applied_receipt",return_value=(self.bound,self.enroll,native,{})),patch(
            "bob_unknown_lab.enrollment_current",return_value=ENROLLED):
            with self.assertRaises(ValueError):
                lab.fixture_create(self.base/"enroll",REVIEW,"a",self.base/"create",client=client)
            self.assertEqual(calls,[])
            created=lab.fixture_create(self.base/"enroll",REVIEW,"a",self.base/"create",client=client,disposable=True)
            self.assertEqual(created["verdict"],"FIXTURE_CREATED")
            self.assertEqual(created["box"],BOX)
            with patch("bob_unknown_lab.make_plan") as plan:
                lab.injection_plan(self.base/"create",created["receipt_sha256"],"box_start","TEST_DEV",self.base/"injection")
                self.assertEqual(plan.call_args.args[1],self.inject)
                with self.assertRaises(ValueError):
                    lab.injection_plan(self.base/"create","0"*64,"box_start","TEST_DEV",self.base/"wrong")
                plan.assert_called_once()
            with self.assertRaises(FileExistsError):
                lab.fixture_create(self.base/"enroll",REVIEW,"a",self.base/"create",client=client,disposable=True)
            self.assertEqual([x[0] for x in calls],["box_create","box_get"])

    def test_recovery_apply_requires_explicit_authority(self):
        directory=self.base/"recovery";directory.mkdir()
        b={**self.bound,"action":"recover-issue","original":ORIGINAL,"issue":"d1-"+"a"*64}
        write_json(directory/"review.json",{"scope":"LOCAL_LIFECYCLE_REVIEW","binding":b})
        sha=file_record(directory/"review.json")["sha256"]
        with patch("bob_lifecycle.apply") as apply,patch("bob_unknown_lab.applied_receipt",return_value=(self.bound,self.inject,self.native(self.inject),{"operation":{"operation_id":ORIGINAL}})) as injected:
            with self.assertRaises(ValueError):
                lab.recover_apply(directory,sha,self.base/"injection",REVIEW,reviewer="fixture")
            apply.assert_not_called()
            lab.recover_apply(directory,sha,self.base/"injection",REVIEW,reviewer="fixture",approve_local=True)
            self.assertEqual(apply.call_args.kwargs["recovery_key"],"unknown-lab-recovery-"+ORIGINAL)
            self.assertTrue(apply.call_args.kwargs["approve_local"])
            injected.return_value=(self.bound,self.inject,self.native(self.inject),{"operation":{"operation_id":"0"*32}})
            with self.assertRaises(ValueError):
                lab.recover_apply(directory,sha,self.base/"injection",REVIEW,reviewer="fixture",approve_local=True)
            apply.assert_called_once()

    def test_new_work_requires_exact_closure_and_different_operation(self):
        # The actual root-owned enrollment record is not accessed.
        native=self.native(self.inject)
        injected={"operation":{"operation_id":ORIGINAL}}
        client=SimpleNamespace(allow_mutations=True)
        client.host_status=lambda:{"commit":COMMIT,"schema_version":10,"native":{"project":PROJECT},
                                   "ready":True,"mcp_ready":True}
        calls=[]
        client.operation_get=lambda oid:{"operation_id":oid,"action":"box_create","state":"SUCCEEDED","box_uuid":BOX}
        def call(tool,args):
            calls.append((tool,args))
            if tool=="box_get":
                return SimpleNamespace(structured={"box":{"box_id":BOX,"native_state":"Running" if any(x[0]=="box_start" for x in calls) else "Stopped"}})
            if tool=="box_start":
                self.assertEqual(args["idempotency_key"],"unknown-lab-new-work-"+ORIGINAL)
                return SimpleNamespace(structured={"operation_id":WORK})
            raise AssertionError(tool)
        client.call=call
        client.poll_operation=lambda oid,seconds:{"operation_id":oid,"action":"box_start","state":"SUCCEEDED",
                                                "box_uuid":BOX,"native_operation_id":"native-start"}
        verified={"verdict":"INDEPENDENT_DURABLE_RECOVERY_VERIFIED","original":ORIGINAL,
                  "recovery_operation":RECOVERY,"expected_original_state":"UNKNOWN",
                  "expected_claim_protection":"REVIEWED_RELEASED"}
        with patch("bob_unknown_lab.applied_receipt",return_value=(self.bound,self.inject,native,injected)),patch(
            "bob_unknown_lab.ENROLLMENT") as enrollment,patch("bob_unknown_lab.file_record",return_value={"sha256":ENROLLED}),patch(
            "bob_unknown_lab.read_record",return_value={"EnrolledNS":time.time_ns()-1000}),patch(
            "bob_recovery_observe.observe_recovery",return_value={**verified,"verdict":"REVIEW_REQUIRED"}) as observe:
            enrollment.lstat.return_value=SimpleNamespace(st_uid=0,st_nlink=1,st_mode=0o100600)
            with self.assertRaises(ValueError):
                lab.new_work(self.base/"inject",REVIEW,self.base/"recover",REVIEW,self.base/"refused",client=client,disposable=True)
            self.assertEqual(calls,[])
            observe.return_value=verified
            out=lab.new_work(self.base/"inject",REVIEW,self.base/"recover",REVIEW,self.base/"new",client=client,disposable=True)
            self.assertEqual(out["verdict"],"FIXTURE_NEW_WORK_VERIFIED")
            self.assertEqual(out["new_operation"],WORK)
            self.assertTrue(out["operability_verified"])
            self.assertEqual([x[0] for x in calls],["box_get","box_start","box_get"])

if __name__=="__main__":
    unittest.main()
