"""P2 original review artifact and explicit decision binding."""
import copy
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import zipfile

import release_review_choice as c
import release_candidate as candidate
import release_version_plan as p
import release_prepare as prep
from test_release_version_plan import A,B,snapshot,release

class ChoiceTests(unittest.TestCase):
    def setUp(self):
        self.comp=p.compare_catalogs(snapshot(A),snapshot(B))
        self.e={**{k:self.comp[k] for k in ("baseline_source","candidate_source","baseline_fingerprint","candidate_fingerprint")},
                "paths_sha256":p.fingerprint(["internal/state/schema.go"]),"kind":"review","policy":"BOXWEAVE_AUTO_CLASSIFICATION_V1"}
        self.plan={"status":"audit_only","advisory_status":"review","stable_baseline":release(source=A),"rc_baseline":None,
                   "candidate_source":B,"baseline_fingerprint":self.comp["baseline_fingerprint"],"candidate_fingerprint":self.comp["candidate_fingerprint"],
                   "paths_sha256":self.e["paths_sha256"],"contract_changes":[],"classification":"review","reason":"unresolved",
                   "decision_evidence":self.e,"previous_rc_delta":None}
        self.bundle={"format":1,"source":B,"channel":"stable","run_id":42,"attempt":1,
                     "captures":{A:snapshot(A),B:snapshot(B)},"audit":self.plan,"reviews":{}}
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.z=Path(tmp.name)/"capture.zip"
        with zipfile.ZipFile(self.z,"w") as z:z.writestr("capture.json",json.dumps(self.bundle))
        now=datetime.now(timezone.utc)
        self.run={"id":42,"run_attempt":1,"head_sha":B,"head_branch":"v1","event":"workflow_dispatch","path":c.WORKFLOW,
                  "repository":{"id":candidate.REPO_ID},"head_repository":{"id":candidate.REPO_ID},"status":"completed"}
        self.job={"id":43,"name":"read-only-release-preparation","run_id":42,"run_attempt":1,"head_sha":B,
                  "status":"completed","conclusion":"success","started_at":(now-timedelta(minutes=3)).isoformat(),
                  "completed_at":(now-timedelta(seconds=1)).isoformat(),
                  "steps":[{"name":"Capture exact source without write credentials","status":"completed","conclusion":"success"}]}
        self.meta={"id":44,"name":"v1-release-preparation-42-1","digest":"sha256:"+hashlib.sha256(self.z.read_bytes()).hexdigest(),
                   "size_in_bytes":self.z.stat().st_size,"created_at":(now-timedelta(minutes=1)).isoformat(),
                   "expires_at":(now+timedelta(days=1)).isoformat(),"expired":False,
                   "workflow_run":{"id":42,"head_sha":B,"repository_id":candidate.REPO_ID,"head_repository_id":candidate.REPO_ID}}
        self.api=Mock()
        self.api.get.side_effect=lambda path:copy.deepcopy({
            "actions/runs/42/attempts/1":self.run,
            "actions/runs/42/attempts/1/jobs?per_page=100":{"total_count":1,"jobs":[self.job]},
            "actions/runs/42/artifacts?per_page=100":{"total_count":1,"artifacts":[self.meta]},
            "actions/artifacts/44":self.meta}[path])
        self.api.archive.side_effect=lambda i,path:path.write_bytes(self.z.read_bytes())

    def original(self):
        return c.load_original(self.api,B,"stable",42,1)

    def test_exact_artifact_and_choice(self):
        prior,origin=self.original()
        self.assertEqual(prior,self.bundle)
        reviews=c.reviews_from_packet(prior["audit"],self.plan,"patch","Reviewed semantics",origin,"fixture")
        self.assertEqual(p.classify(self.comp,["internal/state/schema.go"],reviews[A])["kind"],"patch")
        self.assertEqual(reviews[A]["candidate_source"],B)
        self.assertEqual(origin["artifact_id"],44)

    def test_expiry_source_job_digest_and_archive_errors(self):
        for obj,key,value in ((self.run,"head_sha",A),(self.run,"head_branch","other"),(self.job,"conclusion","failure"),
                              (self.meta,"expired",True),(self.meta,"digest","sha256:"+"f"*64)):
            old=obj[key];obj[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.original()
            obj[key]=old
        self.api.archive.side_effect=lambda i,path:path.write_bytes(b"wrong")
        with self.assertRaises(ValueError):self.original()

    def test_choice_cannot_override_drift_or_version_conflict(self):
        prior,origin=self.original()
        current=copy.deepcopy(self.plan);current["paths_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"packet changed"):
            c.reviews_from_packet(prior["audit"],current,"patch","reviewed",origin,"fixture")
        current=copy.deepcopy(self.plan);current["decision_evidence"]["kind"]="patch"
        with self.assertRaisesRegex(ValueError,"version conflict"):
            c.reviews_from_packet(current,current,"patch","reviewed",origin,"fixture")

    def test_contract_change_cannot_be_patch_or_none(self):
        _,origin=self.original()
        current=copy.deepcopy(self.plan);current["decision_evidence"]["candidate_fingerprint"]="f"*64
        for choice in ("patch","no-release"):
            with self.assertRaises(ValueError):
                c.reviews_from_packet(current,current,choice,"reviewed",origin,"fixture")

    def test_bad_inputs(self):
        self.assertIsNone(c.validate_choice("automatic","","1",""))
        self.assertEqual(c.validate_choice("patch","42","1","reviewed"),(42,1))
        for args in (("automatic","42","1",""),("patch","","1","reviewed"),
                     ("patch","42","0","reviewed"),("patch","42","1",""),("override","42","1","yes")):
            with self.assertRaises(ValueError):c.validate_choice(*args)

    def test_prepare_reuses_exact_capture_not_advisory_verdict(self):
        with patch("release_review_choice.load_original",return_value=(self.bundle,{"run_id":42,"attempt":1,"artifact_id":44,"archive_sha256":"a"*64,"packet_sha256":"b"*64})),patch.object(prep.planner,"plan",side_effect=[self.plan,{"advisory_status":"proposed"}]) as plan:
            b=prep.capture_bundle(Path("."),B,45,"stable",{},read_token="fixture",review_choice="patch",review_run="42",review_attempt="1",review_reason="reviewed",actor="fixture")
        self.assertEqual(b["review_origin"]["artifact_id"],44)
        self.assertEqual(plan.call_count,2)
        self.assertEqual(plan.call_args.kwargs["capture_source"](Path("."),B),snapshot(B))
        with self.assertRaises(ValueError):plan.call_args.kwargs["capture_source"](Path("."),"c"*40)
        with patch.object(prep.planner,"plan",return_value={"status":"proposed"}):
            result=prep.plan_from_bundle(Path("."),B,45,"stable",b,Mock(),[])
        self.assertEqual(result["review_origin"],b["review_origin"])

if __name__=="__main__":unittest.main()
