"""Native review model: real journal/packet bytes, no external release authority."""
import copy
from contextlib import nullcontext
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock,patch
import zipfile

import release_artifact_fetch as fetch
import release_candidate as candidate
import release_controller_recovery as recovery
import release_intent as intent
import release_native_approval as n
import release_publication as pub
import release_publication_http as http
import release_publish_prepared as entry
import release_version_plan as p
import test_release_publication as fixture

class NativeReviewTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.PublicationTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f
        receipt=f.report["native"]["lanes"][0]
        self.native_run=receipt["original"]["run_id"]
        self.native_attempt=receipt["original"]["attempt"]
        self.dispatch=receipt["receipt"]["ci"]["dispatch_source"]
        self.env={"BOXWEAVE_RELEASE_APPROVAL_MODE":"native","GITHUB_ACTIONS":"true",
                  "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":"vanishs/boxweave",
                  "GITHUB_REF":"refs/heads/v1","GITHUB_REF_PROTECTED":"true",
                  "GITHUB_WORKFLOW_REF":"vanishs/boxweave/"+n.WORKFLOW+"@refs/heads/v1",
                  "GITHUB_WORKFLOW_SHA":self.dispatch,"GITHUB_SHA":self.dispatch,
                  "GITHUB_RUN_ID":str(self.native_run),"GITHUB_RUN_ATTEMPT":"1",
                  "GITHUB_JOB":"publication-review"}
        self.run={"id":self.native_run,"run_attempt":1,"head_sha":self.dispatch,
                  "event":"workflow_dispatch","head_branch":"v1","path":n.WORKFLOW,"status":"in_progress",
                  "workflow_id":12,"repository":{"id":candidate.REPO_ID},
                  "head_repository":{"id":candidate.REPO_ID},"actor":{"id":8},"triggering_actor":{"id":8}}
        self.config={"id":71,"name":n.ENVIRONMENT,
                     "deployment_branch_policy":{"protected_branches":True,"custom_branch_policies":False},
                     "protection_rules":[{"type":"required_reviewers","id":72,
                         "prevent_self_review":False,"reviewers":[{"type":"User","reviewer":{"type":"User","id":8,"login":"fixture"}}]}]}
        self.review={"state":"approved","comment":n.PREFIX+" https://github.com/vanishs/boxweave/pull/225",
                     "environments":[{"id":71,"name":n.ENVIRONMENT}],
                     "user":{"id":8,"login":"fixture","type":"User"}}
        self.history=[]
        self.api=Mock()
        self.api.get.side_effect=self.get
        self.root=f.root
        self.source_patch=patch.object(n,"source_context",return_value={"controller":f.source,"controller_delta_sha256":p.fingerprint([])})
        self.source_patch.start();self.addCleanup(self.source_patch.stop)
        self.report_patch=patch.object(n,"original_report",return_value=f.report)
        self.report_patch.start();self.addCleanup(self.report_patch.stop)
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.z=Path(self.tmp.name)/"packet.zip"
        self.jobs=[];self.artifacts=[];self.meta={}
        self.api.archive.side_effect=lambda aid,path:path.write_bytes(self.z.read_bytes())

    def get(self,path):
        rid=self.run["id"]
        return copy.deepcopy({"actions/runs/"+str(rid):self.run,
             "environments/"+n.ENVIRONMENT:self.config,
             "actions/runs/"+str(rid)+"/approvals":self.history,
             f"actions/runs/{rid}/attempts/1/jobs?per_page=100":{"total_count":len(self.jobs),"jobs":self.jobs},
             f"actions/runs/{rid}/artifacts?per_page=100":{"total_count":len(self.artifacts),"artifacts":self.artifacts},
             "actions/artifacts/74":self.meta}[path])

    def package(self,packet):
        now=datetime.now(timezone.utc)
        run=self.run["id"]
        common={"run_id":run,"run_attempt":1,"head_sha":self.dispatch}
        self.jobs=[{**common,"id":73,"name":n.PACKET_JOB,"status":"completed","conclusion":"success",
                    "started_at":(now-timedelta(minutes=4)).isoformat(),
                    "completed_at":(now-timedelta(minutes=2)).isoformat(),
                    "steps":[{"name":s,"status":"completed","conclusion":"success"} for s in (n.PACKET_STEP,n.UPLOAD_STEP)]},
                   {**common,"id":75,"name":n.PUBLISH_JOB,"status":"in_progress",
                    "started_at":(now-timedelta(minutes=1)).isoformat()}]
        with zipfile.ZipFile(self.z,"w") as z:z.writestr("publication-review.json",json.dumps(packet))
        self.meta={"id":74,"name":f"prepared-publication-review-{run}-1",
                   "digest":"sha256:"+hashlib.sha256(self.z.read_bytes()).hexdigest(),
                   "size_in_bytes":self.z.stat().st_size,"expired":False,
                   "created_at":(now-timedelta(minutes=3)).isoformat(),"expires_at":(now+timedelta(days=1)).isoformat(),
                   "workflow_run":{"id":run,"head_sha":self.dispatch,"repository_id":candidate.REPO_ID,"head_repository_id":candidate.REPO_ID}}
        self.artifacts=[self.meta]
        self.history=[self.review]
        self.env["GITHUB_JOB"]="publish-prepared"

    def make(self):
        self.env["GITHUB_JOB"]="publication-review";self.history=[]
        packet=n.make_packet(self.f.row,self.root,self.env,self.api,self.f.api)
        self.package(packet)
        return packet

    def verify(self):
        return n.verify_packet(self.api,self.f.row,self.root,self.env,self.f.api)

    def test_fresh_approval_bound_to_original_row_and_capsule(self):
        f=self.f;packet=self.make()
        self.assertFalse(packet["publication_authorized"])
        approval,proof,recheck=self.verify()
        recheck()
        self.assertTrue(approval["additional_gates_verified"])
        self.assertEqual(approval["native_review"],proof)
        self.assertEqual(proof["row_sha256"],p.fingerprint(f.row))
        self.assertEqual(proof["acceptance_sha256"],p.fingerprint(f.report))
        f.approval=approval;f.begin()
        self.assertEqual(f.row["publication"]["approval"],approval)
        self.assertEqual(f.api.calls,[])
        intent.validate_intent(f.row)

    def test_missing_denied_duplicate_wrong_user_and_no_attestation(self):
        self.make()
        for history in ([],[dict(self.review,state="rejected")],[self.review,self.review],
                        [dict(self.review,user={"id":99,"login":"foreign","type":"User"})],
                        [dict(self.review,comment="Approved")],
                        [dict(self.review,comment=n.PREFIX)],
                        [dict(self.review,comment=n.PREFIX+" https://example.invalid")]):
            self.history=history
            with self.subTest(history=history),self.assertRaises(ValueError):self.verify()
        self.assertEqual(self.f.api.calls,[])

    def test_attempt_drift_and_preexisting_approval_block(self):
        self.history=[self.review]
        with self.assertRaisesRegex(ValueError,"already exists"):
            n.make_packet(self.f.row,self.root,self.env,self.api,self.f.api)
        self.make()
        self.run["run_attempt"]=2
        with self.assertRaisesRegex(ValueError,"freshness"):self.verify()
        self.run["run_attempt"]=1;self.env["GITHUB_RUN_ATTEMPT"]="2"
        with self.assertRaisesRegex(ValueError,"attempt 1"):self.verify()

    def test_environment_drift_and_self_review(self):
        self.make()
        approval,proof,recheck=self.verify()
        self.config["protection_rules"][0]["prevent_self_review"]=True
        with self.assertRaisesRegex(ValueError,"protection changed"):recheck()
        with self.assertRaisesRegex(ValueError,"packet changed"):self.verify()
        self.make()
        with self.assertRaisesRegex(ValueError,"self-review"):self.verify()
        self.config["protection_rules"]=[]
        with self.assertRaisesRegex(ValueError,"required reviewers"):self.make()

    def test_corrupt_expired_or_wrong_packet(self):
        packet=self.make()
        self.meta["expired"]=True
        with self.assertRaisesRegex(ValueError,"expired"):self.verify()
        self.meta["expired"]=False
        self.jobs[0]["conclusion"]="failure"
        with self.assertRaises(ValueError):self.verify()
        self.jobs[0]["conclusion"]="success"
        self.api.archive.side_effect=lambda aid,path:path.write_bytes(b"foreign")
        with self.assertRaises(ValueError):self.verify()
        self.api.archive.side_effect=lambda aid,path:path.write_bytes(self.z.read_bytes())
        self.package({**packet,"plan_sha256":"f"*64})
        with self.assertRaisesRegex(ValueError,"packet changed"):self.verify()

    def test_partial_native_reauthorization_and_no_replay(self):
        f=self.f
        self.make();f.approval,proof,_=self.verify();f.begin()
        f.api.lost="tag"
        with self.assertRaises(ConnectionError):f.step()
        f.reload()
        capsule=copy.deepcopy(f.row["publication"])
        self.run["id"]+=1;self.env["GITHUB_RUN_ID"]=str(self.run["id"])
        self.env["BW_PUBLICATION_RESUME"]=f.row["intent_id"]
        self.make();approval,new,recheck=self.verify()
        self.assertEqual(approval,f.approval)
        self.assertNotEqual(new["run_id"],proof["run_id"])
        f.row=intent.transition(f.store,f.row,"PUBLISHING",native_reauthorizations=[new])
        self.assertEqual(f.row["publication"],capsule)
        with self.assertRaises(ValueError):
            intent.apply_event(f.row,"PUBLISHING",{"native_reauthorizations":[new,new]})
        for _ in range(15):
            if f.row["state"]=="PUBLISHED":break
            f.step()
        self.assertEqual(f.row["state"],"PUBLISHED")
        self.assertEqual(f.api.calls,["tag","draft",*["upload"]*6,"publish"])

    def test_legacy_capsule_not_replaced(self):
        f=self.f
        f.approval.update(acceptance_run_id=self.native_run,acceptance_attempt=self.native_attempt,
                          acceptance_dispatch_source=self.dispatch)
        f.begin()
        self.run["id"]+=1;self.env["GITHUB_RUN_ID"]=str(self.run["id"])
        self.env["BW_PUBLICATION_RESUME"]=f.row["intent_id"]
        self.make()
        with self.assertRaisesRegex(ValueError,"cannot replace original legacy"):self.verify()

    def test_changed_report_cannot_reserve_or_publish(self):
        f=self.f;packet=self.make();approval,proof,recheck=self.verify()
        f.api.native_authorization=recheck
        f.api.http=Mock()
        changed=copy.deepcopy(f.report)
        changed["quality"]["check_id"]+=1
        def recover(*args):
            shutil.copytree(f.directory,args[3])
            return changed
        with patch.object(entry,"exact_report",side_effect=recover):
            with self.assertRaisesRegex(ValueError,"approval acceptance identity changed"):
                entry.run(f.store,f.api,self.api,f.row,f.root,self.env,approval,native_proof=proof)
        self.assertEqual(f.store.get(f.row["intent_id"]),f.row)
        self.assertEqual(f.api.calls,[])

    def test_changed_review_context_and_receipt_refused(self):
        f=self.f;packet=self.make()
        changed=copy.deepcopy(packet)
        changed["review_context"]["reason"]="changed"
        self.package(changed)
        with self.assertRaisesRegex(ValueError,"packet changed"):self.verify()
        self.package(packet)
        approval,proof,_=self.verify()
        proof["candidate_seal_sha256"]="0"*64
        f.approval=approval
        with self.assertRaisesRegex(ValueError,"receipt does not bind"):f.begin()
        self.assertEqual(f.api.calls,[])

    def test_real_http_guard_rechecks_before_write(self):
        h=Mock();publisher=http.Publisher(h,{"fixture":True},Mock())
        publisher.require_authorized=Mock()
        publisher.find_release=Mock(return_value=None);publisher.read_tag=Mock(return_value=None)
        publisher.native_authorization=Mock(side_effect=ValueError("native approval changed"))
        with self.assertRaisesRegex(ValueError,"native approval changed"):
            publisher.create_tag("v1.0.1","a"*40)
        h.json.assert_not_called()

    def test_read_endpoints_are_narrow(self):
        a=fetch.Actions("fixture")
        for path in ("actions/runs/42/approvals","actions/runs/42/pending_deployments","environments/boxweave-release-publication"):
            self.assertEqual(a.request(path).get_method(),"GET")
        for path in ("actions/runs/42/pending_deployments?attempt=2","environments/foreign",
                     "actions/runs/42/approvals?attempt=2","environments/boxweave-release-publication/variables"):
            with self.assertRaises(ValueError):a.request(path)
        self.assertEqual(n.mode({}),"legacy")
        with self.assertRaises(ValueError):n.mode({"BOXWEAVE_RELEASE_APPROVAL_MODE":"unknown"})

if __name__=="__main__":unittest.main()
