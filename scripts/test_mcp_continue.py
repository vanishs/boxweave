"""Review existing receipts without treating missing receipts as non-admission."""
import json
from pathlib import Path
import tempfile
import unittest
from mcp_continue import review, recovery_review
from types import SimpleNamespace
from mcp_suite_batch import inspect_journal

RUN="continuation-test-01"
OID="a"*32
HEAD="b"*40
PROJECT="user-1001"


class Client:
    allow_mutations=False
    def __init__(self, state="UNKNOWN", ref=RUN):
        self.state=state
        self.ref=ref
        self.calls=[]
    def host_status(self):
        self.calls.append("host_status")
        return {"native":{"project":PROJECT},"commit":HEAD}
    def operation_get(self,oid):
        self.calls.append("operation_get")
        return {"operation_id":oid,"work_ref":self.ref,"state":self.state}


class ContinueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"journal"
        self.events=[{"event":"start","run_id":RUN,"suite":"test"},
                     {"event":"intent","step":"create","mutation":True,
                      "tool":"box_create","idempotency_key":RUN+"-create"},
                     {"event":"receipt","step":"create","operation_id":OID},
                     {"event":"intent","step":"other","mutation":True,
                      "tool":"box_create","idempotency_key":RUN+"-other"}]
        self.write()
    def write(self):
        self.path.write_text("".join(json.dumps(x)+"\n" for x in self.events))
    def test_unknown_and_missing_receipt(self):
        c=Client()
        result=review(self.path,expected_run=RUN,client=c,project=PROJECT,commit=HEAD)
        self.assertEqual(c.calls,["host_status","operation_get"])
        self.assertEqual(result["verdict"],"REVIEW_REQUIRED")
        self.assertEqual(result["observations"][0]["next_check"],"INSPECT_ORIGINAL_RECOVERY")
        self.assertEqual(result["next_check"],"REVIEW_WORK_HISTORY_NO_RECEIPT")
        self.assertFalse(result["safe_to_retry_unknown"])
    def test_identity_mismatch(self):
        with self.assertRaises(ValueError):
            review(self.path,expected_run="wrong")
        c=Client()
        with self.assertRaises(ValueError):
            review(self.path,expected_run=RUN,client=c,project="wrong",commit=HEAD)
        self.assertEqual(c.calls,["host_status"])
        with self.assertRaises(ValueError):
            review(self.path,expected_run=RUN,client=Client(ref="wrong"),project=PROJECT,commit=HEAD)
    def test_native_recovery_review(self):
        class InspectClient(Client):
            def call(self,tool,args):
                self.calls.append(tool)
                if args!={"mode":"inspect","operation_id":OID}:
                    raise AssertionError("not exact read")
                return SimpleNamespace(structured={"diagnosis":{"original_operation_id":OID,
                       "original_state":self.state,"disposition":"SAFE_RECOVER","reason":"OBSERVED",
                       "claim_protection":"RETAINED","proposed_action":"SETTLE"},
                       "native_retried":False,"next_action":{"kind":"RECONCILE_ORIGINAL"}})
        c=InspectClient()
        result=recovery_review(c,OID,project=PROJECT,commit=HEAD)
        self.assertEqual(c.calls,["host_status","operation_get","operation_recover"])
        self.assertEqual(result["verdict"],"REVIEW_REQUIRED")
        self.assertEqual(result["native_next_action"],"RECONCILE_ORIGINAL")
        self.assertFalse(result["safe_to_retry_unknown"])

    def test_conflicting_original(self):
        self.events.append({"event":"observation","step":"create","operation_id":"c"*32})
        self.write()
        with self.assertRaises(ValueError):
            inspect_journal(self.path)
    def test_recorded_complete_is_not_current_postcondition(self):
        self.events=self.events[:3]+[{"event":"step","step":"create","verdict":"PASS"},
                                    {"event":"finish","verdict":"PASS","tool_calls":2}]
        self.write()
        result=review(self.path,expected_run=RUN,client=Client("SUCCEEDED"),project=PROJECT,commit=HEAD)
        self.assertEqual(result["verdict"],"RECORDED_COMPLETE_ORIGINALS_OBSERVED")
        self.assertEqual(result["observations"][0]["next_check"],"VERIFY_POSTCONDITION")
