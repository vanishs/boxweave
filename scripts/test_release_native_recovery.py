"""Synthetic multi-invocation native provenance and durable reference tests."""
import copy
import json
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch
import zipfile

import release_acceptance as accept
import release_acceptance_reference as refs
import release_candidate as candidate
import release_evidence_reuse as reuse
import release_intent as intents
import release_native_approval as approval
import release_native_recovery as recovery
import release_prepared_evidence as native
import release_review_packet as review
import release_version_plan as policy
from test_release_intent_remote_store import GitFixture
from release_intent_remote_store import RemoteStore
import test_release_prepared_evidence as fixture


class MixedEvidence(TestCase):
    def setUp(self):
        f=fixture.PreparedEvidenceTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f
        self.store=RemoteStore(GitFixture())
        core,rc=policy.parse_tag(f.claim["tag"])
        plan={"status":"proposed","inventory_scope":"authenticated","candidate_source":f.claim["source"],
              "tag":f.claim["tag"],"version":policy.core_tag(core)[1:],"binary_version":f.claim["tag"][1:],
              "channel":"rc" if rc else "stable","version_change":False,"version_pr":None}
        row=intents.admit(self.store,plan,run_id=21,actor="fixture")
        f.claim.update(run_id=21,intent_id=row["intent_id"],plan_sha256=row["plan_sha256"])
        f.seal.update(build_claim=f.claim,intent_id=row["intent_id"])
        row=intents.transition(self.store,row,"SOURCE_READY",merged_source=f.claim["source"],candidate_build=f.claim)
        from release_seal_journal import bind
        self.row=bind(self.store,f.claim,policy.fingerprint(f.seal))
        for i,lane in enumerate(native.required_lanes(),1):
            f.receipts[lane].update(claim=f.claim,seal_sha256=policy.fingerprint(f.seal))
            f.add_receipt(lane,i)
        f.run["status"]="completed"
        self.aggregate=recovery.invocation(22,1,"e"*40)
        self.run={**f.run,"id":22,"head_sha":"e"*40,"status":"in_progress"}
        self.jobs=[]
        self.arts=[]
        f.api.get.side_effect=self.get
        self.quality={"source":f.claim["source"],"app_id":15368,"check_id":1,"conclusion":"success"}

    def get(self,path):
        f=self.f
        if path=="actions/runs/22/attempts/1":
            return self.run
        if path=="actions/runs/22/attempts/1/jobs?per_page=100":
            return {"total_count":len(self.jobs),"jobs":self.jobs}
        if path=="actions/runs/22/artifacts?per_page=100":
            return {"total_count":len(self.arts),"artifacts":self.arts}
        if path.startswith("actions/artifacts/"):
            aid=int(path.rsplit("/",1)[1])
            return next(a for a in f.arts+self.arts if a["id"]==aid)
        return f.get(path)

    def add_fresh(self,lane):
        f=self.f
        i=native.required_lanes().index(lane)
        job={**f.jobs[i],"id":1000+i,"run_id":22,"head_sha":"e"*40,"conclusion":"success"}
        self.jobs.append(job)
        receipt=copy.deepcopy(f.receipts[lane])
        receipt["ci"].update(run_id=22,dispatch_source="e"*40)
        receipt["report"]["transcript_sha256"]=policy.fingerprint({"fresh":lane})
        self.archive(2000+i,native.native_name(f.claim,lane,22,1),"native.json",receipt)

    def archive(self,aid,name,member,data):
        f=self.f
        path=f.x.d/f"new-{aid}.zip"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr(member,json.dumps(data,sort_keys=True))
        f.archives[aid]=path
        self.arts.append({"id":aid,"name":name,"expired":False,"size_in_bytes":path.stat().st_size,
                          "digest":"sha256:"+candidate.sha(path.read_bytes()),
                          "created_at":f.created,"expires_at":f.expires,
                          "workflow_run":{"id":22,"head_sha":"e"*40,
                                          "repository_id":candidate.REPO_ID,"head_repository_id":candidate.REPO_ID}})

    def select(self,**kw):
        f=self.f
        return recovery.plan(f.api,f.claim,f.seal,self.aggregate,**kw)

    def report(self,selection):
        f=self.f
        cross=recovery.collect(f.api,f.claim,f.seal,selection,self.aggregate)
        return accept.report(f.claim,f.seal,cross,self.quality)

    def retain(self,report):
        f=self.f
        self.jobs.append({"name":"prepared-exact-native-crosswalk","id":9000,"run_id":22,
                          "run_attempt":1,"head_sha":"e"*40,"status":"completed","conclusion":"success",
                          "started_at":f.start,"completed_at":f.end,
                          "steps":[fixture.good_step(x) for x in ("Reacquire immutable candidate and collect original CI evidence",
                                                                  "Retain verified acceptance report")]})
        self.archive(9001,"prepared-native-crosswalk-22-1","native-crosswalk.json",report)
        loaded,origin=reuse.original_report(f.api,f.claim,22,1,"e"*40,with_origin=True)
        self.assertEqual(loaded,report)
        return {"format":1,"claim_sha256":policy.fingerprint(f.claim),
                "seal_sha256":policy.fingerprint(f.seal),"report_sha256":policy.fingerprint(report),
                "producer":self.aggregate,"original":origin,"supersedes":None}

    def test_29_plus_1_and_bound_resume(self):
        f=self.f
        lane="scoped-delete-wal-after"
        i=native.required_lanes().index(lane)
        f.jobs[i]["conclusion"]="failure"
        selection=self.select()
        self.assertEqual(selection["fresh"],[lane])
        self.assertEqual(len(selection["reuse"]),29)
        self.add_fresh(lane)
        report=self.report(selection)
        self.assertEqual(report["format"],2)
        self.assertEqual(report["coverage"]["mapped_original_markers"],72)
        self.assertEqual(sum(p["original"]["run_id"]==21 for p in report["native"]["lanes"]),29)
        self.assertEqual(review.packet(report)["approval_template"]["acceptance_run_id"],22)
        ref=self.retain(report)
        row=refs.bind(self.store,self.row,ref)
        self.assertEqual(refs.bind(self.store,row,ref),row)
        # New adapter and new dispatch must select the same accepted producer.
        row=RemoteStore(self.store.http).get(row["intent_id"])
        self.assertEqual(approval.acceptance_identity(row,{"BW_PUBLICATION_RESUME":row["intent_id"]}),(22,1,"e"*40))
        self.assertEqual(refs.read_reference(f.api,row,ref),report)
        with patch.object(reuse.fetch,"acquire_prepared",return_value=f.seal),patch.object(reuse.fetch,"quality_checks"),patch.object(accept,"quality_check",return_value=self.quality):
            self.assertEqual(reuse.exact_report(f.api,f.claim,Path("."),Path("unused"),22,1,"e"*40,
                                              bound_digest=ref["seal_sha256"],reference=ref),report)
        template=review.packet(report)["approval_template"]
        refs.require_approval(row,template)
        with self.assertRaises(ValueError):
            refs.require_approval(row,{**template,"acceptance_run_id":21})
        with self.assertRaises(ValueError):
            refs.bind(self.store,self.row,ref)
        f.arts[0]["expired"]=True
        with self.assertRaises(ValueError):
            reuse.revalidate_native(f.api,f.claim,f.seal,report)

    def test_30_plus_0(self):
        selection=self.select()
        self.assertEqual(len(selection["reuse"]),30)
        self.assertEqual(selection["fresh"],[])
        report=self.report(selection)
        self.assertEqual(recovery.report_invocation(report),self.aggregate)
        self.assertEqual({p["original"]["run_id"] for p in report["native"]["lanes"]},{21})
        self.retain(report)

    def test_0_plus_30(self):
        selection=self.select(force_fresh=True)
        self.assertEqual(selection["reuse"],[])
        self.assertEqual(selection["fresh"],native.required_lanes())
        for lane in selection["fresh"]:
            self.add_fresh(lane)
        report=self.report(selection)
        self.assertEqual(report["format"],1)
        self.assertEqual(recovery.report_invocation(report),self.aggregate)
        self.retain(report)

    def test_missing_expired_foreign_altered_and_duplicate(self):
        f=self.f
        f.arts[0]["expired"]=True
        f.jobs[1]["head_sha"]="f"*40
        f.archives[f.arts[2]["id"]].write_bytes(b"corrupt")
        f.arts.pop(3)
        selection=self.select()
        self.assertEqual(selection["fresh"],native.required_lanes()[:4])
        forged=copy.deepcopy(selection)
        forged["reuse"][0]["original"]["run_id"]=99
        with self.assertRaises(ValueError):
            self.report(forged)
        # A transcript shared by two otherwise successful lanes is not reuse.
        lane=native.required_lanes()[5]
        f.receipts[lane]["report"]["transcript_sha256"]=f.receipts[native.required_lanes()[4]]["report"]["transcript_sha256"]
        # Restore the removed list entry to keep fixture indexing coherent.
        f.arts.insert(3,{**f.arts[2],"id":999,"name":"unrelated"})
        f.add_receipt(lane,6)
        self.assertEqual(self.select()["reuse"],[])

    def test_selected_receipt_cannot_drift_or_relabel(self):
        f=self.f
        selection=self.select()
        f.arts[0]["expires_at"]=f.end
        with self.assertRaises(ValueError):
            self.report(selection)
        f.arts[0]["expires_at"]=f.expires
        report=self.report(selection)
        changed=copy.deepcopy(report["native"])
        changed["lanes"][0]["original"]["run_id"]=22
        changed["lanes"][0]["receipt"]["ci"].update(run_id=22,dispatch_source="e"*40)
        with self.assertRaises(ValueError):
            accept.report(f.claim,f.seal,changed,self.quality)

    def test_supersession_pins_invalid_prior_and_append_only(self):
        f=self.f
        report=self.report(self.select())
        ref=self.retain(report)
        row=refs.bind(self.store,self.row,ref)
        with patch.object(reuse.fetch,"quality_checks"),patch.object(accept,"quality_check",return_value=self.quality):
            with self.assertRaisesRegex(ValueError,"still valid"):
                refs.require_supersession(f.api,row,ref["report_sha256"],row["intent_id"])
        f.arts[0]["expired"]=True
        with self.assertRaises(ValueError):
            refs.require_supersession(f.api,row,"0"*64,row["intent_id"])
        refs.require_supersession(f.api,row,ref["report_sha256"],row["intent_id"])
        new=copy.deepcopy(ref)
        new.update(report_sha256="a"*64,supersedes=ref["report_sha256"],producer=recovery.invocation(23,1,"f"*40))
        new["original"].update(run_id=23,name="prepared-native-crosswalk-23-1",job_id=9002,artifact_id=9003)
        nextrow=refs.bind(self.store,row,new)
        self.assertEqual(nextrow["acceptance_refs"],[ref,new])
        with self.assertRaises(ValueError):
            intents.apply_event(nextrow,"SOURCE_READY",{"acceptance_refs":[new]})
        with self.assertRaises(ValueError):
            refs.bind(self.store,nextrow,ref)
        self.assertEqual(RemoteStore(self.store.http).get(row["intent_id"]),nextrow)


if __name__=="__main__":
    main()
