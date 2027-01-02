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
        self.f=fixture.PublicationTests()
        self.f.automatic_rc_fixture=getattr(self,"automatic_rc_fixture",False)
        self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f
        receipt=f.report["native"]["lanes"][0]
        self.native_run=receipt["original"]["run_id"]
        self.native_attempt=receipt["original"]["attempt"]
        self.dispatch=receipt["receipt"]["ci"]["dispatch_source"]
        self.env={"BW_PUBLICATION_ENVIRONMENT":n.ENVIRONMENT,"GITHUB_ACTIONS":"true",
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
        self.auto_config={"id":76,"name":n.AUTO_ENVIRONMENT,
                          "deployment_branch_policy":{"protected_branches":True,"custom_branch_policies":False},
                          "protection_rules":[]}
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
             "environments/"+n.AUTO_ENVIRONMENT:self.auto_config,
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

    def test_recorded_resume_routes_only_published_receipt(self):
        f=self.f
        f.begin()
        f.until("PUBLISHED")
        env={**self.env,"BW_PUBLICATION_RESUME":f.row["intent_id"],"BW_CHANNEL":"rc"}
        with patch("release_controller_recovery.verify_resume_controller") as controller, \
                patch.object(f.api,"public_release",side_effect=AssertionError("anonymous unavailable")):
            result=n.recorded_resume(f.row,self.root,env,self.api,f.api)
            self.assertTrue(result["closeout_only"])
            self.assertFalse(result["publication_authorized"])
            self.assertEqual(result["receipt"],f.row["publication_receipt"])
            controller.assert_called_once()
            self.assertIsNone(n.recorded_resume(f.row,self.root,{**env,"BW_PUBLICATION_RESUME":""},self.api,f.api))
            with self.assertRaises(ValueError):
                n.recorded_resume(f.row,self.root,{**env,"BW_CHANNEL":"stable"},self.api,f.api)
            with self.assertRaises(ValueError):
                n.recorded_resume(f.row,self.root,{**env,"BW_PUBLICATION_RESUME":"e"*64},self.api,f.api)
            import release_closeout as closeout
            done=intent.transition(f.store,f.row,"PUBLISHED",closeout={"format":1,"stage":"COMPLETE","scope":"RC_NO_STABLE_MUTATION"})
            self.assertFalse(n.recorded_resume(done,self.root,env,self.api,f.api)["closeout_only"])

    def test_core_authorization_preserves_evidence_and_rechecks_policy(self):
        self.env["BOXWEAVE_RELEASE_AUTO_CORE"]="true"
        self.config["protection_rules"]=[]
        packet=self.make()
        self.assertEqual(packet["review_required"],[])
        self.history=[]
        approval,proof,recheck=self.verify()
        self.assertEqual(proof["format"],5)
        self.assertFalse(approval["additional_gates_verified"])
        self.assertNotIn("reviewer_id",proof)
        recheck()
        self.f.approval=approval
        self.f.begin()
        with self.assertRaises(ValueError):
            n.validate_proof({**proof,"policy":"unknown"})
        self.config["protection_rules"]=[{"type":"wait_timer"}]
        with self.assertRaises(ValueError):
            recheck()

    def test_core_setting_never_overrides_reviewers(self):
        self.env["BOXWEAVE_RELEASE_AUTO_CORE"]="true"
        self.make()
        self.history=[]
        with self.assertRaises(ValueError):
            self.verify()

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

    def test_reconstructed_report_requires_fresh_review_and_exact_digest(self):
        f=self.f
        self.env["BW_PUBLICATION_RESUME"]=f.row["intent_id"]
        # The original claim, not a later convenient run, defines recovery.
        original=f.row["candidate_build"]
        self.report_patch.stop()
        report=copy.deepcopy(f.report)
        # Fixtures use a separate native run. Bind the synthetic lane receipts
        # to the original build invocation for this reconstruction case.
        for lane in report["native"]["lanes"]:
            lane["original"]["run_id"]=original["run_id"]
            lane["original"]["attempt"]=original["attempt"]
            lane["receipt"]["ci"].update(run_id=original["run_id"],attempt=original["attempt"],
                                         dispatch_source=original["dispatch_source"])
        with patch.object(n,"original_report",return_value=None) as retained,patch.object(recovery,"candidate_data",return_value=nullcontext((self.root,None))),patch("release_evidence_reuse.exact_report",return_value=report) as rebuilt:
            packet=self.make()
        retained.assert_called_once_with(self.api,original,original["run_id"],original["attempt"],
                                         original["dispatch_source"],allow_reconstruction=True)
        rebuilt.assert_called_once()
        self.assertEqual(rebuilt.call_args.kwargs['bound_digest'],f.row.get('candidate_seal_sha256'))
        self.assertFalse(packet["publication_authorized"])
        self.assertEqual(packet["acceptance_sha256"],p.fingerprint(report))
        self.history=[]
        with self.assertRaisesRegex(ValueError,"missing or ambiguous native publication approval"):
            self.verify()
        self.history=[self.review]
        approval,proof,_=self.verify()
        self.assertEqual(approval["acceptance_sha256"],p.fingerprint(report))
        self.assertEqual(proof["format"],2)
        self.assertEqual(f.api.calls,[])

    def test_missing_denied_duplicate_wrong_user(self):
        self.make()
        for history in ([],[dict(self.review,state="rejected")],[self.review,self.review],
                        [dict(self.review,user={"id":99,"login":"foreign","type":"User"})]):
            self.history=history
            with self.subTest(history=history),self.assertRaises(ValueError):self.verify()
        self.assertEqual(self.f.api.calls,[])

    def test_optional_comment_bound_to_actual_review_without_recording_text(self):
        self.make()
        for comment in (None,"","Approved","arbitrary comment","中文"):
            review=dict(self.review,comment=comment)
            self.history=[review]
            approval,proof,recheck=self.verify()
            self.assertEqual(proof["format"],2)
            self.assertEqual(proof["attestation"],n.BUTTON_ATTESTATION)
            self.assertEqual(proof["review_sha256"],p.fingerprint(review))
            self.assertEqual(approval["evidence"],["https://github.com/vanishs/boxweave/actions/runs/"+str(self.run["id"])])
            recheck()
            self.history=[dict(review,comment="changed")]
            with self.assertRaisesRegex(ValueError,"approval changed"):recheck()
        self.assertEqual(self.f.api.calls,[])

    def test_wrong_environment_output_cannot_authorize_publication(self):
        self.make()
        self.env["BW_PUBLICATION_ENVIRONMENT"]=n.AUTO_ENVIRONMENT
        with self.assertRaisesRegex(ValueError,"routing changed"):self.verify()
        self.assertEqual(self.f.api.calls,[])

    def test_historical_receipt_retains_legacy_attestation_validation(self):
        self.make()
        approval,proof,_=self.verify()
        original={**proof,"format":1,"attestation":self.review["comment"]}
        n.validate_proof(original)
        with self.assertRaises(ValueError):n.validate_proof({**original,"attestation":""})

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
        self.assertEqual(f.api.calls,["tag","draft",*["upload"]*7,"publish"])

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
        def recover(*args,**kwargs):
            self.assertEqual(kwargs.get('bound_digest'),f.row.get('candidate_seal_sha256'))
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
        self.assertEqual(a.request("environments/"+n.AUTO_ENVIRONMENT).get_method(),"GET")

class AutomaticRCPolicyTests(unittest.TestCase):
    def setUp(self):
        from test_release_auto_review import AutoReviewTests
        self.g=AutoReviewTests();self.g.setUp();self.addCleanup(self.g.doCleanups)
        self.g.write("VERSION","1.0.1\n")
        self.g.write("V1_PUBLISHED_RELEASE","v1.0.0\n")
        self.g.write("README.md","new\n")
        self.g.write("scripts/release_candidate.py","# provenance only\n")
        self.g.write("install.sh",(self.g.root/"install.sh").read_text().replace("old message","new diagnostic wording"))
        self.source=self.g.commit("reviewed narrow delta")
        self.plan={"tag":"v1.0.1-rc.1","stable_baseline":{"source":self.g.base,"tag":"v1.0.0"},
                   "baseline_fingerprint":"a"*64,"candidate_fingerprint":"a"*64,"contract_changes":[]}

    def decision(self,source=None,**plan):
        return n.rc_applicability({"plan":{**self.plan,**plan},"merged_source":source or self.source},self.g.root)

    def test_real_git_narrow_delta_and_stable_never_automatic(self):
        self.assertIsNone(self.decision())  # a newly added selector is not trusted
        self.g.git("reset","--hard",self.g.base)
        self.g.write("V1_PUBLISHED_RELEASE","v1.0.0\n")
        self.g.base=self.g.commit("existing stable selector")
        self.plan["stable_baseline"]["source"]=self.g.base
        self.g.write("VERSION","1.0.1\n")
        self.g.write("README.md","new\n")
        self.g.write("scripts/release_candidate.py","# provenance only\n")
        self.g.write("install.sh",(self.g.root/"install.sh").read_text().replace("old message","new diagnostic wording"))
        self.source=self.g.commit("narrow")
        decision=self.decision()
        self.assertEqual(decision["additional_gate_scope"],"NO_ADDITIONAL_PRODUCT_GATE_INPUT_CHANGE")
        self.assertIn("ARM64_LIFECYCLE_NOT_RUN",decision["limitations"])
        self.assertEqual(decision,self.decision())
        self.assertIsNone(self.decision(tag="v1.0.1"))
        self.assertIsNone(self.decision(candidate_fingerprint="b"*64))
        self.assertIsNone(self.decision(contract_changes=[{"change":"modified"}]))
        for path,value in (("internal/state/schema.go","package state\nconst Schema=9\n"),
                           ("internal/control/box.go","package control\nfunc List(){println(1)}\n"),
                           ("tests/changed.sh","echo removed gate\n"),
                           (".github/workflows/v1-release-orchestration.yml","name: changed builder\n"),
                           ("scripts/release_prepared_build.py","# changed build flags\n"),
                           ("install.sh","#!/bin/sh\necho changed\n"),
                           ("VERSION","1.0.2\n")):
            self.g.git("reset","--hard",self.source)
            self.g.write(path,value)
            self.assertIsNone(self.decision(self.g.commit("unknown")))

    def test_automatic_packet_and_original_journal_receipt(self):
        g=NativeReviewTests();g.automatic_rc_fixture=True;g.setUp();self.addCleanup(g.doCleanups)
        f=g.f
        decision={"policy":n.RC_POLICY,"source":f.source,
                  "baseline_source":f.row["plan"]["stable_baseline"]["source"],
                  "catalog_sha256":"a"*64,"delta_sha256":"b"*64,"decisions_sha256":"c"*64,
                  "additional_gate_scope":"NO_ADDITIONAL_PRODUCT_GATE_INPUT_CHANGE",
                  "limitations":["ARM64_LIFECYCLE_NOT_RUN","PUBLIC_WAN_SEPARATE_NOT_INFERRED"]}
        # Actual git applicability is tested above. Here exercise real packet,
        # run, archive, protected route and durable publication state transitions.
        with patch.object(n,"rc_applicability",return_value=decision):
            packet=g.make()
            g.history=[]
            g.env["BW_PUBLICATION_ENVIRONMENT"]=n.AUTO_ENVIRONMENT
            approval,proof,recheck=g.verify()
            self.assertEqual(packet["rc_applicability"],decision)
            self.assertEqual(proof["format"],3)
            self.assertEqual(approval["approved_by"],n.RC_POLICY)
            self.assertNotIn("reviewer_id",proof)
            recheck()
            g.auto_config["protection_rules"]=[{"type":"required_reviewers"}]
            with self.assertRaises(ValueError):recheck()
            g.auto_config["protection_rules"]=[]
            g.env["BW_PUBLICATION_ENVIRONMENT"]=n.ENVIRONMENT
            with self.assertRaisesRegex(ValueError,"routing changed"):g.verify()
            g.env["BW_PUBLICATION_ENVIRONMENT"]=n.AUTO_ENVIRONMENT
            f.approval=approval;f.begin()
            intent.validate_intent(f.row)
            self.assertEqual(f.row["publication"]["approval"]["native_review"],proof)
            with self.assertRaises(ValueError):n.validate_proof({**proof,"tag":proof["tag"].split("-rc.")[0]})
            f.api.lost="tag"
            with self.assertRaises(ConnectionError):f.step()
            f.reload()
            g.run["id"]+=1;g.env["GITHUB_RUN_ID"]=str(g.run["id"])
            g.env["BW_PUBLICATION_RESUME"]=f.row["intent_id"]
            g.make();g.history=[]
            approval2,proof2,_=g.verify()
            self.assertEqual(approval2,approval)
            self.assertNotEqual(proof2["run_id"],proof["run_id"])
            changed={**proof2,"rc_policy":{**decision,"delta_sha256":"e"*64}}
            changed["policy_sha256"]=p.fingerprint(changed["rc_policy"])
            with self.assertRaisesRegex(ValueError,"applicability changed"):
                intent.apply_event(f.row,"PUBLISHING",{"native_reauthorizations":[changed]})
            f.row=intent.transition(f.store,f.row,"PUBLISHING",native_reauthorizations=[proof2])
            f.until("PUBLISHED")
            intent.validate_intent(f.row)
            self.assertEqual(f.api.calls,["tag","draft",*["upload"]*7,"publish"])
            self.assertEqual(f.api.latest,21)

    def test_automatic_environment_requires_existing_protected_policy(self):
        api=Mock()
        api.get.return_value={"id":72,"name":n.AUTO_ENVIRONMENT,
                             "deployment_branch_policy":{"protected_branches":True,"custom_branch_policies":False},
                             "protection_rules":[]}
        config=n.automatic_environment(api)
        self.assertEqual(config["name"],n.AUTO_ENVIRONMENT)
        api.get.return_value["protection_rules"]=[{"type":"required_reviewers"}]
        with self.assertRaises(ValueError):n.automatic_environment(api)
        api.get.return_value["protection_rules"]=[]
        api.get.return_value["deployment_branch_policy"]["protected_branches"]=False
        with self.assertRaises(ValueError):n.automatic_environment(api)

if __name__=="__main__":unittest.main()
