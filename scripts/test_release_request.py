"""Owner comment bridge with real request parsing and mocked GitHub boundary."""
import copy
import http.client
import io
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import urllib.error

import release_request as r
from ci_read_metrics import Metrics
from release_plan import PlannerReadFailure

SOURCE="a"*40
INTENT="b"*64
COMMENT=9182
RUN=9213
OWNER={"login":r.OWNER,"id":r.OWNER_ID,"type":"User"}
REPO={"full_name":r.PRODUCTION.name,"id":r.PRODUCTION.id,"default_branch":"v1","owner":OWNER}


class RequestTests(unittest.TestCase):
    def setUp(self):
        self.env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"issue_comment",
                  "GITHUB_REPOSITORY":r.PRODUCTION.name,"GITHUB_REPOSITORY_ID":str(r.PRODUCTION.id),
                  "GITHUB_REF":"refs/heads/v1","GITHUB_REF_PROTECTED":"true",
                  "GITHUB_WORKFLOW_REF":r.PRODUCTION.name+"/.github/workflows/"+r.BRIDGE+"@refs/heads/v1",
                  "GITHUB_WORKFLOW_SHA":SOURCE,"GITHUB_SHA":SOURCE,"GITHUB_RUN_ATTEMPT":"1",
                  "GITHUB_RUN_ID":str(RUN),"GITHUB_ACTOR":r.OWNER,"GITHUB_ACTOR_ID":str(r.OWNER_ID),
                  "BOXWEAVE_RELEASE_ROUTE":"unified"}
        self.event={"action":"created","repository":copy.deepcopy(REPO),"sender":copy.deepcopy(OWNER),
                    "issue":{"number":r.ISSUE,"id":r.ISSUE_ID,"state":"open","user":copy.deepcopy(OWNER)},
                    "comment":{"id":COMMENT,"user":copy.deepcopy(OWNER),"author_association":"OWNER",
                               "body":r.PREFIX+"rc "+SOURCE,"created_at":"2026-12-04T18:00:00Z",
                               "updated_at":"2026-12-04T18:00:00Z"}}
        self.api=Mock()
        self.live={**copy.deepcopy(self.event["comment"]),"issue_url":r.PRODUCTION.api+"issues/"+str(r.ISSUE)}
        self.issue=copy.deepcopy(self.event["issue"])
        self.branch={"protected":True,"commit":{"sha":SOURCE}}
        self.rows=[{"id":RUN,"display_title":"Release request #"+str(COMMENT)}]
        self.active=[]
        self.api.get.side_effect=self.get
        self.api.dispatch.return_value={"status":"DISPATCH_ACCEPTED","run_id":67,"url":"https://github.com/vanishs/boxweave/actions/runs/67"}

    def get(self,path):
        if path=="":return copy.deepcopy(REPO)
        if path.startswith("issues/comments/"):return self.live
        if path=="issues/"+str(r.ISSUE):return self.issue
        if path.startswith("actions/workflows/"+r.BRIDGE+"/runs?"):
            return {"total_count":len(self.rows),"workflow_runs":self.rows}
        if path.startswith("actions/workflows/"+r.WORKFLOW+"/runs?"):
            return {"total_count":len(self.active),"workflow_runs":self.active}
        if path=="branches/v1":return self.branch
        raise AssertionError(path)

    def test_exact_authorized_dispatch(self):
        result=r.dispatch(self.api,self.env,self.event)
        self.assertEqual(result["run_id"],67)
        self.api.dispatch.assert_called_once_with({"ref":"v1","inputs":{"channel":"rc",
                        "request_source":SOURCE,"request_comment_id":str(COMMENT)}})

    def test_stable_diagnosis_and_original_resume(self):
        for suffix,expected in (("stable "+SOURCE,{"channel":"stable"}),
                                ("diagnose "+SOURCE+" "+INTENT,{"diagnose_intent":INTENT}),
                                ("resume "+SOURCE+" rc "+INTENT,{"channel":"rc","resume":INTENT}),
                                ("resume-publication "+SOURCE+" stable "+INTENT,{"channel":"stable","resume_publication":INTENT})):
            with self.subTest(suffix=suffix):
                self.event["comment"]["body"]=self.live["body"]=r.PREFIX+suffix
                r.dispatch(self.api,self.env,self.event)
                self.assertEqual(self.api.dispatch.call_args.args[0]["inputs"],{
                    **expected,"request_source":SOURCE,"request_comment_id":str(COMMENT)})

    def test_no_arbitrary_command_shell_ref_or_release_version(self):
        for bad in ("rc","rc "+SOURCE+";echo pwn","rc "+SOURCE+"\n","rc "+SOURCE+" "+INTENT,
                    "stable main","rc "+SOURCE+" stable "+INTENT,"resume "+SOURCE+" "+INTENT,
                    "diagnose "+SOURCE+" stable "+INTENT,"retire "+SOURCE+" "+INTENT,"rc "+SOURCE.upper()):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                r.command(r.PREFIX+bad)

    def test_wrong_actor_scope_and_replay_no_remote_effect(self):
        for key,value in (("GITHUB_RUN_ATTEMPT","2"),("GITHUB_ACTOR_ID","123"),
                          ("GITHUB_REF_PROTECTED","false"),("GITHUB_SHA","b"*40),
                          ("GITHUB_REPOSITORY_ID","1"),("GITHUB_WORKFLOW_REF","foreign"),
                          ("GITHUB_EVENT_NAME","workflow_dispatch"),("BOXWEAVE_RELEASE_ROUTE","legacy"),
                          ("BOXWEAVE_RELEASE_ROUTE",""),("BOXWEAVE_RELEASE_ROUTE","paused")):
            with self.subTest(key=key),self.assertRaises(ValueError):
                r.dispatch(self.api,{**self.env,key:value},self.event)
        self.api.get.assert_not_called()
        self.api.dispatch.assert_not_called()

    def test_forged_event_and_wrong_issue_blocked(self):
        for mutate in (
            lambda e:e.update(action="edited"),
            lambda e:e["issue"].update(pull_request={}),
            lambda e:e["issue"].update(number=r.ISSUE+1),
            lambda e:e["issue"].update(id=1),
            lambda e:e["issue"].update(state="closed"),
            lambda e:e["comment"].update(user={"id":1,"type":"User","login":"other"}),
            lambda e:e["comment"].update(author_association="MEMBER"),
            lambda e:e["comment"].update(updated_at="changed"),
            lambda e:e["repository"].update(default_branch="main"),
        ):
            event=copy.deepcopy(self.event);mutate(event)
            with self.assertRaises(ValueError):r.dispatch(self.api,self.env,event)
        self.api.get.assert_not_called()
        self.api.dispatch.assert_not_called()

    def test_live_drift_duplicate_and_competing_release_block(self):
        self.live["body"]="edited"
        with self.assertRaisesRegex(ValueError,"original request changed"):r.dispatch(self.api,self.env,self.event)
        self.live["body"]=self.event["comment"]["body"]
        self.rows.append({"id":RUN-1,"display_title":"Release request #"+str(COMMENT)})
        with self.assertRaisesRegex(ValueError,"duplicate invocation"):r.dispatch(self.api,self.env,self.event)
        self.rows.pop()
        self.active=[{"id":RUN+1}]
        with self.assertRaisesRegex(ValueError,"already active"):r.dispatch(self.api,self.env,self.event)
        self.active=[]
        self.branch["commit"]["sha"]="c"*40
        with self.assertRaisesRegex(ValueError,"advanced"):r.dispatch(self.api,self.env,self.event)
        self.api.dispatch.assert_not_called()

    def test_paused_allows_only_readonly_diagnosis(self):
        self.event["comment"]["body"]=self.live["body"]=r.PREFIX+"diagnose "+SOURCE+" "+INTENT
        r.dispatch(self.api,{**self.env,"BOXWEAVE_RELEASE_ROUTE":"paused"},self.event)
        self.assertEqual(self.api.dispatch.call_args.args[0]["inputs"]["diagnose_intent"],INTENT)

    def test_post_uncertainty_no_retry_and_receipt_identity(self):
        api=r.API("fixture")
        api.request=Mock(side_effect=TimeoutError("lost reply"))
        with self.assertRaisesRegex(ValueError,"DISPATCH_UNCERTAIN"):api.dispatch({"ref":"v1"})
        api.request.assert_called_once()
        api.request=Mock(return_value=(204,None))
        self.assertEqual(api.dispatch({"ref":"v1"})["status"],"DISPATCH_ACCEPTED_NO_RUN_ID")
        api.request=Mock(return_value=(200,{"workflow_run_id":67,
            "html_url":"https://github.com/vanishs/boxweave/actions/runs/67",
            "run_url":r.PRODUCTION.api+"actions/runs/67"}))
        self.assertEqual(api.dispatch({"ref":"v1"})["run_id"],67)
        api.request.return_value=(200,{"workflow_run_id":67,"html_url":"https://example.invalid"})
        with self.assertRaisesRegex(ValueError,"DISPATCH_UNCERTAIN"):api.dispatch({"ref":"v1"})

    def test_authenticated_get_retry_and_strict_json(self):
        def response(body,status=200):
            value=io.BytesIO(body)
            value.status=status
            value.headers={}
            return value
        def error(code,headers=None):
            return urllib.error.HTTPError("https://example.invalid/?private=fixture",code,
                                          "private body",headers or {},None)
        m=Metrics()
        api=r.API("fixture-token",metrics=m)
        api.opener=Mock()
        api.opener.open.side_effect=[error(429,{"Retry-After":"1"}),error(503),response(b'{"id":1}')]
        with patch("release_plan.time.sleep") as sleep:
            self.assertEqual(api.get("issues/231"),{"id":1})
        self.assertEqual(sleep.call_count,2)
        for call in api.opener.open.call_args_list:
            self.assertEqual(call.args[0].get_method(),"GET")
            self.assertEqual(call.args[0].get_header("Authorization"),"Bearer fixture-token")
        stats=m.report()["rows"][0]
        self.assertEqual((stats["category"],stats["logical"],stats["attempts"],stats["retries"]),
                         ("request-metadata",1,3,2))
        self.assertNotIn("fixture-token",json.dumps(m.report()))
        self.assertNotIn("example.invalid",json.dumps(m.report()))
        for code in (401,403,404):
            with self.subTest(code=code):
                api.opener.reset_mock()
                api.opener.open.side_effect=error(code)
                with patch("release_plan.time.sleep") as sleep, self.assertRaises(PlannerReadFailure):
                    api.get("issues/231")
                sleep.assert_not_called()
                api.opener.open.assert_called_once()
        api.opener.open.side_effect=[response(b'{"id":1,"id":2}')]
        with self.assertRaisesRegex(ValueError,"duplicate JSON key"):
            api.get("issues/231")
        api.opener.open.side_effect=[response(b'{"id":1}',206)]
        with self.assertRaisesRegex(ValueError,"read unavailable"):
            api.get("issues/231")

    def test_dispatch_partial_body_is_uncertain_and_never_retried(self):
        m=Metrics()
        api=r.API("fixture-token",metrics=m)
        api.opener=Mock()
        value=io.BytesIO()
        value.status=200
        value.headers={}
        value.read=Mock(side_effect=http.client.IncompleteRead(b'{"workflow_run_id":'))
        api.opener.open.return_value=value
        with patch("release_plan.time.sleep") as sleep, self.assertRaisesRegex(ValueError,"DISPATCH_UNCERTAIN"):
            api.dispatch({"ref":"v1"})
        sleep.assert_not_called()
        api.opener.open.assert_called_once()
        self.assertEqual(api.opener.open.call_args.args[0].get_method(),"POST")
        stats=m.report()["rows"][0]
        self.assertEqual((stats["category"],stats["attempts"],stats.get("retries",0)),
                         ("request-effect",1,0))

    def test_workflow_narrow_trigger_and_no_secret(self):
        root=Path(__file__).resolve().parent.parent
        w=(root/".github/workflows"/r.BRIDGE).read_text()
        self.assertIn("issue_comment:",w)
        self.assertIn("types: [created]",w)
        self.assertIn("github.event.issue.number == "+str(r.ISSUE),w)
        self.assertIn("github.event.comment.user.id == "+str(r.OWNER_ID),w)
        self.assertIn("!github.event.issue.pull_request",w)
        self.assertIn("github.ref_protected",w)
        self.assertIn("actions: write",w)
        self.assertNotIn("contents: write",w)
        self.assertNotIn("secrets.",w)
        self.assertNotIn("pull_request_target:",w)
        self.assertNotIn("github.event.comment.body }}",w)
        self.assertIn("persist-credentials: false",w)
        self.assertIn("cancel-in-progress: false",w)


if __name__=="__main__":unittest.main()
