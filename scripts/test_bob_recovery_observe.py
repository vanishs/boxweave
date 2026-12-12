"""Read-only independent recovery evidence; fixtures never connect or dispatch."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from bob_lifecycle import RECOVERY_OUTCOMES
from bob_recovery_observe import LOCAL_REASONS, inspect_views, observe_recovery
from bob_workspace import file_record, write_json

PROJECT="user-1001"
ORIGINAL="a"*32
RECOVERY="b"*32
REVIEW="c"*64
COMMIT="d"*40


def views(leaf):
    disposition,state,protection=RECOVERY_OUTCOMES[leaf]
    link={"original_operation_id":ORIGINAL,"operation_id":RECOVERY,
          "state":"SUCCEEDED","disposition":disposition,"at_ns":42,"reason":LOCAL_REASONS.get(disposition,"FIXTURE_REASON")}
    if disposition!="SETTLED":
        link["review_sha256"]=REVIEW
    op={"operation_id":ORIGINAL,"tracking_id":"1"*32,"action":"box_start","state":state,
        "box_uuid":"11111111-1111-4111-8111-111111111111"}
    nav={"source":"SQLITE_SNAPSHOT","operation_state":state,"claim_protection":protection,
         "disposition":"RECOVERY_SETTLED" if disposition=="SETTLED" else "CLAIM_RELEASED_OUTCOME_UNKNOWN",
         "recent_recoveries":[link]}
    if state=="UNKNOWN":
        nav["unknown_incident"]={"unknown_source":"DEV_TOOLS","unknown_reason":"TEST_MISSING_ACK","synthetic":True}
    original={"operation":op,"recovery_navigation":nav}
    recovery={"operation":{"operation_id":RECOVERY,"tracking_id":"2"*32,
                           "action":"operation_recover","state":"SUCCEEDED","box_uuid":op["box_uuid"]},
              "recovery_navigation":{"source":"SQLITE_SNAPSHOT","operation_state":"SUCCEEDED","original_link":link}}
    activity={"source":"SQLITE_SNAPSHOT","scope":PROJECT,"truncated":False,"coverage_details":{
        "authorized_project_only":True,"sqlite_snapshot_only":True},"evidence":{
            "original":deepcopy(op),"recovery_navigation":deepcopy(nav),
            "reviews":[{"decision":"RECOVERY_"+disposition,"at_ns":42}]+
                      ([{"decision":"RELEASED","at_ns":42}] if disposition!="SETTLED" else [])}}
    return original,recovery,activity


class RecoveryObserveTests(unittest.TestCase):
    def result(self,leaf,items):
        return inspect_views(PROJECT,ORIGINAL,RECOVERY,{"leaf":leaf,"review":REVIEW},*items)

    def test_all_supported_leaves_distinguish_original_outcome(self):
        for leaf in RECOVERY_OUTCOMES:
            result=self.result(leaf,views(leaf))
            self.assertEqual(result["verdict"],"INDEPENDENT_DURABLE_RECOVERY_VERIFIED")
            self.assertFalse(result["native_live_verified"])
            self.assertFalse(result["operability_verified"])
            self.assertEqual(result["expected_original_state"],RECOVERY_OUTCOMES[leaf][1])

    def test_independent_evidence_disagreement(self):
        leaf="LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY"
        for mutate in (
            lambda v:v[0]["operation"].update(state="SUCCEEDED"),
            lambda v:v[0]["recovery_navigation"].update(claim_protection="RETAINED"),
            lambda v:v[0]["recovery_navigation"].update(recent_recoveries=[]),
            lambda v:v[1]["operation"].update(operation_id=ORIGINAL),
            lambda v:v[1]["operation"].update(native_operation_id="unexpected-native"),
            lambda v:v[1]["operation"].update(box_uuid="foreign"),
            lambda v:v[0]["recovery_navigation"]["recent_recoveries"][0].update(reason="OTHER"),
            lambda v:v[1]["recovery_navigation"]["original_link"].update(review_sha256="0"*64),
            lambda v:v[2].update(scope="user-99"),
            lambda v:v[2]["coverage_details"].update(sqlite_snapshot_only=False),
            lambda v:v[2]["evidence"]["original"].update(tracking_id="0"*32),
            lambda v:v[2]["evidence"]["recovery_navigation"].update(unknown_incident=None),
            lambda v:v[2]["evidence"].update(reviews=[]),
            lambda v:v[2].update(truncated=True),
            lambda v:v[2]["evidence"]["recovery_navigation"]["recent_recoveries"][0].update(at_ns=43),
            lambda v:v[2]["evidence"]["recovery_navigation"]["recent_recoveries"][0].update(reason="OTHER"),
            lambda v:v[2]["evidence"]["reviews"][0].update(at_ns=43),
            lambda v:v[2]["evidence"]["reviews"].pop(0),
            lambda v:v[2]["evidence"]["reviews"].append({"decision":"RELEASED","at_ns":42}),
            lambda v:v[2]["evidence"]["reviews"].append({"at_ns":42}),
        ):
            items=views(leaf)
            mutate(items)
            self.assertEqual(self.result(leaf,items)["verdict"],"REVIEW_REQUIRED")

    def test_historical_receipt_read_only_continuation(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d).resolve()
            root=base/"src";root.mkdir()
            review=base/"review";review.mkdir()
            (review/"native").mkdir();(review/"apply").mkdir()
            leaf="LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY"
            bound={"action":"recover-issue","project":PROJECT,"original":ORIGINAL,
                   "issue":"d1-"+"3"*64,"source":{"root":str(root),"commit":COMMIT}}
            plan={"version":2,"mode":"SCOPED_V2","scope":PROJECT,"issue_id":bound["issue"],
                  "original_id":ORIGINAL,"original_state":"UNKNOWN","status":"REVIEW_READY",
                  "can_repair":True,"apply_available":True,"observer_uid":0,"native_retried":False,
                  "leaf":leaf,"issue":{"id":bound["issue"],"original_id":ORIGINAL},
                  "witness":{"original_id":ORIGINAL},"issued_ns":1,"expires_ns":120_000_000_001,
                  "installation_sha256":"4"*64,"original_sha256":"5"*64,
                  "ledger_sha256":"6"*64,"review_sha256":REVIEW}
            planfile=review/"native/plan.stdout.json";write_json(planfile,plan)
            write_json(review/"review.json",{"scope":"LOCAL_LIFECYCLE_REVIEW",
                       "verdict":"PLAN_READY_FOR_EXPLICIT_REVIEW","approval_granted":False,
                       "binding":bound,"native_plan":file_record(planfile)})
            digest=file_record(review/"review.json")["sha256"]
            write_json(review/"apply/intent.json",{"receipt_sha256":digest,"source_commit":COMMIT,
                       "action":"recover-issue","project":PROJECT,"issue":bound["issue"],"original":ORIGINAL})
            (review/"apply/apply.log").write_text("fixture")
            local={"verdict":"DURABLE_REVIEW_VERIFIED","recovery_operation":RECOVERY}
            write_json(review/"apply/index.json",{"scope":"LOCAL_LIFECYCLE_EXECUTION","action":"recover-issue",
                       "project":PROJECT,"verdict":"DURABLE_REVIEW_VERIFIED","apply":{"exit_code":0},"verify":local})
            original,recovery,activity=views(leaf)
            calls=[]
            class Reader:
                def call(self,tool,args):
                    calls.append((tool,args))
                    assert tool=="operation_get"
                    return SimpleNamespace(structured={ORIGINAL:original,RECOVERY:recovery}[args["operation_id"]])
                def activity(self,view,**args):
                    calls.append((view,args))
                    assert view=="evidence" and args=={"operation_id":ORIGINAL}
                    return activity
            with patch("bob_recovery_observe.binding",return_value=bound),patch(
                    "bob_recovery_observe.verify",return_value=local):
                result=observe_recovery(review,digest,base/"observation",client=Reader())
                self.assertEqual(result["verdict"],"INDEPENDENT_DURABLE_RECOVERY_VERIFIED")
                self.assertEqual(len(calls),3)
                self.assertTrue((base/"observation/index.json").is_file())
                with self.assertRaises(ValueError):
                    observe_recovery(review,"0"*64,base/"wrong",client=Reader())
                self.assertEqual(len(calls),3)
                with self.assertRaises(ValueError):
                    observe_recovery(review,digest,review/"bad",client=Reader())
                self.assertFalse((review/"bad").exists())
                self.assertEqual(len(calls),3)

if __name__=="__main__":
    unittest.main()
