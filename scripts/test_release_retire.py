"""Retirement/replan fault injection; no live publication or deletion."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

import release_intent as i
import release_prepare as prep
import release_retire as r
import release_version_plan as policy
from release_intent_remote_store import RemoteStore
from release_intent_store import SQLiteStore
from test_release_intent import A,B,C,Api,plan,good_check
from test_release_intent_remote_store import GitFixture


class RetireTests(unittest.TestCase):
    def setUp(self):
        self.g=GitFixture()
        self.store=RemoteStore(self.g)
        self.api=Api()
        self.row=i.admit(self.store,plan(change=False),run_id=11,actor="fixture")
        self.row=i.advance(self.store,self.api,self.row)
        self.approval={"intent_id":self.row["intent_id"],"revision":self.row["revision"],
                       "reason":"ORIGINAL_CANDIDATE_UNAVAILABLE","reviewed_by":"fixture","evidence":"original failed"}
        self.publisher=Mock()
        self.publisher.find_release.return_value=None
        self.publisher.read_tag.return_value=None
        self.actions=Mock()
        self.run={"id":11,"run_attempt":1,"status":"completed","conclusion":"failure",
                  "repository":{"id":r.pub.candidate.REPO_ID},"head_repository":{"id":r.pub.candidate.REPO_ID},
                  "event":"workflow_dispatch","head_branch":"v1","path":".github/workflows/v1-release-orchestration.yml"}
        self.actions.get.return_value=self.run
        self.refs=Mock(return_value={})

    def retire(self):
        return r.retire(self.store,self.api,self.publisher,self.actions,self.refs,self.row["intent_id"],self.approval,22)

    def failed_rc(self):
        import release_build_claim as claims
        from release_repository import PRODUCTION
        from test_release_version_plan import snapshot,release
        self.store=RemoteStore(GitFixture())
        origin={"format":1,"kind":"branch","repository":PRODUCTION.plan_identity(),
                "ref":"refs/heads/feat/fixture","source":B,"controller_source":A,
                "lineage_anchor":A,"pr":None}
        comparison=policy.compare_catalogs(snapshot(A),snapshot(B))
        proposed=policy.propose([release(source=A)],[],"1.0.0","rc",
                                {"kind":"patch","reason":"fixture"},comparison,rc_origin=origin)
        proposed["inventory_scope"]="authenticated"
        self.row=i.admit(self.store,proposed,run_id=11,actor="fixture")
        self.row=i.transition(self.store,self.row,"SOURCE_READY",merged_source=B)
        claim,_=claims.bind(self.store,{"state":"SOURCE_READY","intent_id":self.row["intent_id"],
                                        "plan_sha256":self.row["plan_sha256"],"prepared_source":B,
                                        "tag":proposed["tag"]},11,1,A)
        self.row=self.store.get(self.row["intent_id"])
        self.run.update(head_sha=A)
        self.artifacts=[{"id":1,"name":"release-preparation-fixture"}]
        self.actions.get.side_effect=lambda path: (
            {"total_count":len(self.artifacts),"artifacts":self.artifacts}
            if "/artifacts?" in path else self.run)
        return claim

    def test_failed_rc_auto_retire_then_stable_prepare(self):
        self.failed_rc()
        key=self.row["intent_id"]
        with self.assertRaisesRegex(ValueError,"another intent"):
            prep.original(self.store,22,"","stable")
        approval=r.automatic_review(self.row,self.actions,"fixture",22)
        self.assertEqual(approval["revision"],self.row["revision"])
        result=r.retire(self.store,self.api,self.publisher,self.actions,self.refs,key,approval,22,automatic=True)
        self.assertEqual(result["state"],"RETIRED")
        self.assertEqual(self.store.reserved_tags(),[])
        with patch.object(prep,"plan_from_bundle",return_value=plan(change=False)):
            prepared=prep.prepare(Path("."),A,22,"fixture","stable",self.store,self.api,Mock(),{},wait_seconds=0)
        self.assertEqual(prepared["state"],"SOURCE_READY")
        self.assertNotEqual(prepared["intent_id"],key)
        self.assertEqual(self.store.get(key),result)

    def test_auto_retirement_refuses_partial_artifact_or_changed_attempt_or_effect(self):
        from release_build_claim import artifact_name
        claim=self.failed_rc()
        for arch in ("amd64","arm64",None):
            self.artifacts.append({"id":2,"name":artifact_name(claim,arch),"expired":True})
            self.assertIsNone(r.automatic_review(self.row,self.actions,"fixture",22))
            self.artifacts.pop()
        for field,value in (("status","in_progress"),("conclusion","cancelled"),
                            ("conclusion","success"),("run_attempt",2),("head_sha",C)):
            old=self.run[field]; self.run[field]=value
            self.assertIsNone(r.automatic_review(self.row,self.actions,"fixture",22))
            self.run[field]=old
        approval=r.automatic_review(self.row,self.actions,"fixture",22)
        self.artifacts.append({"id":2,"name":artifact_name(claim,"amd64")})
        with self.assertRaisesRegex(ValueError,"evidence changed"):
            r.retire(self.store,self.api,self.publisher,self.actions,self.refs,
                     self.row["intent_id"],approval,22,automatic=True)
        self.artifacts.pop()
        self.publisher.find_release.return_value={"id":7,"draft":True}
        with self.assertRaisesRegex(ValueError,"tag, release"):
            r.retire(self.store,self.api,self.publisher,self.actions,self.refs,
                     self.row["intent_id"],approval,22,automatic=True)
        self.assertEqual(self.store.get(self.row["intent_id"]),self.row)
        self.publisher.find_release.return_value=None
        self.row=i.transition(self.store,self.row,"SOURCE_READY",candidate_seal_sha256="d"*64)
        self.assertIsNone(r.automatic_review(self.row,self.actions,"fixture",22))

    def test_dispatch_review_no_environment_variable_and_readback(self):
        self.failed_rc()
        approval=r.dispatch_review(self.row,"ORIGINAL_CANDIDATE_UNAVAILABLE","fixture","rc")
        self.assertEqual(approval["revision"],self.row["revision"])
        with self.assertRaisesRegex(ValueError,"channel"):
            r.dispatch_review(self.row,"ORIGINAL_CANDIDATE_UNAVAILABLE","fixture","stable")
        result=r.retire(self.store,self.api,self.publisher,self.actions,self.refs,
                        self.row["intent_id"],approval,22)
        self.assertEqual(r.dispatch_review(result,approval["reason"],"fixture","rc"),approval)
        with self.assertRaisesRegex(ValueError,"differs"):
            r.dispatch_review(result,approval["reason"],"other","rc")

    def test_lost_reply_and_replan_same_tag_new_identity(self):
        self.g.lost=True
        with self.assertRaises(ConnectionError):
            self.retire()
        self.store=RemoteStore(self.g)
        result=self.retire()
        self.assertEqual(result["state"],"RETIRED")
        self.assertEqual(self.store.reserved_tags(),[])
        self.assertEqual(self.store.get(self.row["intent_id"]),result)
        with patch.object(prep,"plan_from_bundle",return_value=self.row["plan"]):
            prepared=prep.prepare(Path("."),A,22,"fixture","stable",self.store,self.api,Mock(),{},wait_seconds=0)
        self.assertEqual(prepared["state"],"SOURCE_READY")
        self.assertNotEqual(prepared["intent_id"],result["intent_id"])
        fresh=self.store.get(prepared["intent_id"])
        self.assertEqual(fresh["plan"]["retired_predecessors"],[result["intent_id"]])
        self.assertEqual(self.store.reserved_tags(),[result["plan"]["tag"]])
        self.assertNotIn("candidate_build",fresh)
        self.assertEqual(self.api.calls,[])

    def test_no_retire_existing_effect_or_unsettled_run(self):
        for field,value in (("status","in_progress"),("path","foreign")):
            original=self.run[field]
            self.run[field]=value
            with self.assertRaisesRegex(ValueError,"not settled"):
                self.retire()
            self.run[field]=original
        self.publisher.find_release.return_value={"id":7,"draft":True}
        with self.assertRaisesRegex(ValueError,"tag, release"):
            self.retire()
        self.publisher.find_release.return_value=None
        self.refs.return_value={"refs/heads/release/"+self.row["plan"]["tag"]:A}
        with self.assertRaisesRegex(ValueError,"tag, release"):
            self.retire()
        self.assertEqual(self.store.get(self.row["intent_id"]),self.row)

    def test_approval_bound_and_stale_reason(self):
        self.approval["revision"]+=1
        with self.assertRaisesRegex(ValueError,"current revision"):
            self.retire()
        self.approval["revision"]-=1
        self.approval["reason"]="STALE_SOURCE"
        with self.assertRaisesRegex(ValueError,"not stale"):
            self.retire()
        self.api.head=C
        self.assertEqual(self.retire()["state"],"RETIRED")

    def test_open_pr_requires_normal_closure(self):
        self.store=RemoteStore(GitFixture())
        self.api=Api()
        self.row=i.admit(self.store,plan(),run_id=11,actor="fixture")
        while self.row["state"]!="PR_READY":
            self.row=i.advance(self.store,self.api,self.row)
        self.approval.update(intent_id=self.row["intent_id"],revision=self.row["revision"])
        with self.assertRaisesRegex(ValueError,"close original PR"):
            self.retire()
        self.api.pr["state"]="closed"
        self.assertEqual(self.retire()["state"],"RETIRED")
        self.assertEqual(self.api.calls,["branch","pr"])

    def test_sqlite_retains_record_and_requires_lineage(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.store=SQLiteStore(Path(tmp)/"journal.db")
            self.addCleanup(self.store.close)
            self.row=i.admit(self.store,plan(change=False),run_id=11,actor="fixture")
            self.row=i.advance(self.store,self.api,self.row)
            result=self.retire()
            self.assertEqual(self.store.reserved_tags(),[])
            with self.assertRaisesRegex(ValueError,"lineage"):
                i.admit(self.store,plan(source=C,change=False),run_id=22,actor="fixture")
            new=i.admit(self.store,{**plan(change=False),"retired_predecessors":[result["intent_id"]]},
                        run_id=22,actor="fixture")
            self.assertNotEqual(new["intent_id"],result["intent_id"])
            self.assertEqual(self.store.get(result["intent_id"]),result)

    def test_review_shape_and_terminal_transition(self):
        self.assertEqual(r.review(json.dumps(self.approval)),self.approval)
        with self.assertRaises(ValueError):
            r.review(json.dumps({**self.approval,"extra":True}))
        retired=self.retire()
        with self.assertRaises(ValueError):
            i.transition(self.store,retired,"SOURCE_READY")
        with self.assertRaises(ValueError):
            prep.prepare(Path("."),A,22,"fixture","stable",self.store,self.api,Mock(),
                         resume_id=retired["intent_id"],wait_seconds=0)


if __name__=="__main__":
    unittest.main()
