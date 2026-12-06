"""Recorded-state diagnostics must not expose approval or assert fresh PASS."""
import json
import unittest

import release_diagnostics as d
import release_diagnostic_observations as o
from release_publication_http import HttpFailure
import release_intent as i
from release_intent_remote_store import RemoteStore
from test_release_intent import plan,Api
from test_release_intent_remote_store import GitFixture


class DiagnosticsTests(unittest.TestCase):
    def test_recorded_state_no_fresh_pass_and_no_review_content(self):
        store=RemoteStore(GitFixture())
        row=i.admit(store,plan(change=False),run_id=11,actor="fixture-private")
        row=i.advance(store,Api(),row)
        result=d.describe(row)
        self.assertEqual(result["state"],"SOURCE_READY")
        self.assertIn("original candidate",result["next_action"])
        self.assertFalse(result["fresh_remote_verification"])
        self.assertNotIn("fixture-private",json.dumps(result))
        self.assertEqual(store.get(row["intent_id"]),row)

    def test_all_states_have_recovery_guidance(self):
        self.assertEqual(set(d.ACTIONS),set(i.STATES))


class ControlObservationTests(unittest.TestCase):
    def test_original_review_readback_is_not_new_approval(self):
        from unittest.mock import Mock
        from release_native_approval import ENVIRONMENT,AUTO_ENVIRONMENT,WORKFLOW
        from release_repository import PRODUCTION
        import release_version_plan as policy
        api=Mock()
        config={"id":91,"name":ENVIRONMENT,
                "deployment_branch_policy":{"protected_branches":True,"custom_branch_policies":False},
                "protection_rules":[{"type":"required_reviewers","id":92,
                    "prevent_self_review":False,"reviewers":[{"type":"User",
                        "reviewer":{"id":42,"type":"User"}}]}]}
        auto={"id":93,"name":AUTO_ENVIRONMENT,"deployment_branch_policy":
              {"protected_branches":True,"custom_branch_policies":False},"protection_rules":[]}
        review={"state":"approved","user":{"id":42,"type":"User","login":"fixture"},
                "comment":"historical text","environments":[{"id":91,"name":ENVIRONMENT}]}
        run={"id":17,"run_attempt":1,"head_sha":"a"*40,"head_branch":"v1",
             "event":"workflow_dispatch","path":WORKFLOW,"repository":{"id":PRODUCTION.id},
             "head_repository":{"id":PRODUCTION.id},"status":"completed","conclusion":"success"}
        data={"environments/"+ENVIRONMENT:config,"environments/"+AUTO_ENVIRONMENT:auto,
              "actions/runs/17":run,"actions/runs/17/approvals":[review]}
        api.get.side_effect=lambda p:data[p]
        row={"publication":{"approval":{"native_review":{"format":1,"run_id":17,"attempt":1,
                "dispatch_source":"a"*40,"environment_id":91,"reviewer_id":42,
                "review_sha256":policy.fingerprint(review)}}}}
        result=d.observe_controls(row,api)
        self.assertEqual(result["manual_environment"]["status"],"POLICY_OBSERVED")
        self.assertEqual(result["automatic_rc_environment"]["status"],"POLICY_OBSERVED")
        self.assertEqual(result["historical_button_readback"]["status"],"ORIGINAL_REVIEW_MATCHED")
        self.assertFalse(result["publication_authorized"])
        self.assertEqual(result["empty_comment_hosted_delivery"],"NOT_RUN")
        self.assertEqual(result["automatic_rc_hosted_delivery"],"NOT_RUN")
        review["comment"]="changed"
        self.assertEqual(d.observe_controls(row,api)["historical_button_readback"]["status"],"NOT_ESTABLISHED")
        auto["protection_rules"]=[{"type":"required_reviewers"}]
        self.assertEqual(d.observe_controls(row,api)["automatic_rc_environment"]["status"],"POLICY_UNESTABLISHED")


class ObservationTests(unittest.TestCase):
    def setUp(self):
        from test_release_publication import PublicationTests
        from datetime import datetime,timedelta,timezone
        from unittest.mock import Mock
        self.f=PublicationTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.row=self.f.row
        c=self.row["candidate_build"];self.claim=c
        self.run_id=c["run_id"];self.attempt=c["attempt"];self.source=c["dispatch_source"]
        import release_candidate as candidate
        from release_build_claim import artifact_name
        self.run={"id":self.run_id,"run_attempt":self.attempt,"head_sha":self.source,
                  "head_branch":"v1","event":"workflow_dispatch","path":o.WORKFLOW,
                  "repository":{"id":candidate.REPO_ID},"head_repository":{"id":candidate.REPO_ID},
                  "status":"completed","conclusion":"failure"}
        self.current=dict(self.run)
        self.jobs=[{"id":1,"run_id":self.run_id,"run_attempt":self.attempt,"head_sha":self.source,
                    "name":"prepared-exact-native-crosswalk","status":"completed","conclusion":"success"}]
        expires=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
        names=[artifact_name(c),artifact_name(c,"amd64"),artifact_name(c,"arm64"),
               f"prepared-native-crosswalk-{self.run_id}-{self.attempt}"]
        self.arts=[{"id":n+1,"name":name,"expired":False,"expires_at":expires,
                    "workflow_run":{"id":self.run_id,"head_sha":self.source,
                                    "repository_id":candidate.REPO_ID,"head_repository_id":candidate.REPO_ID}}
                   for n,name in enumerate(names)]
        self.pending=[]
        self.api=Mock();self.api.get.side_effect=self.get
        self.reader=Mock();self.reader.public_release.side_effect=HttpFailure("GET",404)

    def get(self,path):
        base=f"actions/runs/{self.run_id}"
        if path==base+"/pending_deployments":
            if isinstance(self.pending,Exception):raise self.pending
            return self.pending
        return {base:self.current,base+f"/attempts/{self.attempt}":self.run,
                base+f"/attempts/{self.attempt}/jobs?per_page=100":{"total_count":len(self.jobs),"jobs":self.jobs},
                base+"/artifacts?per_page=100":{"total_count":len(self.arts),"artifacts":self.arts}}[path]

    def status(self):
        obs=o.observe(self.row,self.api,self.reader)
        status,action=o.guidance(self.row,d.describe(self.row),obs)
        self.assertFalse(obs["authorization_verified"])
        self.assertFalse(obs["archive_bytes_verified"])
        self.assertEqual(self.f.store.get(self.row["intent_id"]),self.row)
        return status,action,obs

    def test_original_metadata_not_acceptance(self):
        status,_,obs=self.status()
        self.assertEqual(status,"ORIGINAL_ACCEPTANCE_RETAINED")
        self.assertFalse(obs["public_release"]["draft_or_tag_absence_established"])
        self.arts[0]["expired"]=True
        self.assertEqual(self.status()[0],"ORIGINAL_EVIDENCE_EXPIRED")
        self.arts.pop(0)
        self.assertEqual(self.status()[0],"ORIGINAL_ARTIFACT_NOT_OBSERVED")

    def test_failed_crosswalk_diagnostic_is_possible_not_pass(self):
        self.jobs[0]["conclusion"]="failure"
        self.arts.pop()
        status,action,obs=self.status()
        self.assertEqual(status,"ORIGINAL_CROSSWALK_RECONSTRUCTION_POSSIBLE")
        self.assertIn("resume_publication",action)
        self.assertFalse(obs["archive_bytes_verified"])
        self.assertFalse(obs["authorization_verified"])
        self.arts[0]["expired"]=True
        self.assertEqual(self.status()[0],"ORIGINAL_EVIDENCE_EXPIRED")

    def test_pending_environment_and_attempt_drift(self):
        self.current["status"]="in_progress"
        self.pending=[{"environment":{"name":"boxweave-release-publication","id":1}}]
        self.assertEqual(self.status()[0],"AWAITING_ENVIRONMENT_REVIEW")
        self.pending=HttpFailure("GET",403)
        status,_,obs=self.status()
        self.assertEqual(status,"ORIGINAL_RUN_ACTIVE")
        self.assertEqual(obs["original_runs"][0]["pending_publication_review"],"OBSERVATION_UNAVAILABLE")
        self.current["run_attempt"]+=1
        self.assertEqual(self.status()[0],"ORIGINAL_ATTEMPT_DRIFT")

    def test_wrong_run_metadata_unavailable(self):
        self.run["head_sha"]="0"*40
        _,_,obs=self.status()
        self.assertEqual(obs["original_runs"][0]["status"],"OBSERVATION_UNAVAILABLE")

    def test_public_conflict_and_tag_read_failure(self):
        self.reader.public_release.side_effect=None
        self.reader.public_release.return_value={"id":123,"tag_name":self.claim["tag"],"draft":False}
        self.reader.public_tag.side_effect=HttpFailure("GET",404)
        self.assertEqual(self.status()[0],"PUBLIC_TAG_UNVERIFIED")
        self.reader.public_tag.side_effect=None
        self.reader.public_tag.return_value=self.claim["source"]
        self.assertEqual(self.status()[0],"PUBLIC_IDENTITY_CONFLICT")

    def test_published_missing_readback_and_no_retirement_after_effect(self):
        self.f.begin();self.row=self.f.row
        self.arts[0]["expired"]=True
        status,action,_=self.status()
        self.assertEqual(status,"ORIGINAL_EVIDENCE_EXPIRED")
        self.assertIn("Retirement and rebuilding are prohibited",action)
        for _ in range(15):
            if self.f.row["state"]=="PUBLISHED":break
            self.f.step()
        self.row=self.f.row
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.status()[0],"PUBLIC_READBACK_DISCREPANCY")

if __name__=="__main__":
    unittest.main()
