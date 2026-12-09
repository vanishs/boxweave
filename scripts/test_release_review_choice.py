"""P2 original review artifact and explicit decision binding."""
import copy
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import Mock,patch
import zipfile

import release_review_choice as c
import release_candidate as candidate
import release_version_plan as p
import release_prepare as prep
from test_release_version_plan import A,B,C,snapshot,release

def pick(stable="automatic",rc="automatic"):
    return c.selected_choices(stable,rc,"Stable reason" if stable!="automatic" else "",
                              "RC reason" if rc!="automatic" else "")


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
        self.jobs=[self.job]
        self.api=Mock()
        self.api.get.side_effect=lambda path:copy.deepcopy({
            "actions/runs/42/attempts/1":self.run,
            "actions/runs/42/attempts/1/jobs?per_page=100":{"total_count":len(self.jobs),"jobs":self.jobs},
            "actions/runs/42/artifacts?per_page=100":{"total_count":1,"artifacts":[self.meta]},
            "actions/artifacts/44":self.meta}[path])
        self.api.archive.side_effect=lambda i,path:path.write_bytes(self.z.read_bytes())

    def original(self):
        return c.load_original(self.api,B,"stable",42,1)

    def test_exact_artifact_and_choice(self):
        prior,origin=self.original()
        self.assertEqual(prior,self.bundle)
        reviews=c.reviews_from_packet(prior["audit"],self.plan,pick("patch"),origin,"fixture")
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
            c.reviews_from_packet(prior["audit"],current,pick("patch"),origin,"fixture")
        current=copy.deepcopy(self.plan);current["decision_evidence"]["kind"]="patch"
        with self.assertRaisesRegex(ValueError,"version conflict"):
            c.reviews_from_packet(current,current,pick("patch"),origin,"fixture")

    def test_contract_change_cannot_be_patch_or_none(self):
        _,origin=self.original()
        current=copy.deepcopy(self.plan);current["decision_evidence"]["candidate_fingerprint"]="f"*64
        for choice in ("patch","no-release"):
            with self.assertRaises(ValueError):
                c.reviews_from_packet(current,current,pick(choice),origin,"fixture")

    def test_bad_inputs(self):
        self.assertIsNone(c.validate_choices("automatic","automatic","","1","",""))
        self.assertEqual(c.validate_choices("minor","patch","42","1","stable","rc"),(42,1))
        self.assertEqual(c.validate_choices("automatic","patch","42","1","","rc"),(42,1))
        for args in (("automatic","automatic","42","1","",""),("patch","automatic","","1","reviewed",""),
                     ("patch","automatic","42","0","reviewed",""),("patch","automatic","42","1","",""),
                     ("override","automatic","42","1","yes",""),("automatic","patch","42","1","stray","yes"),
                     ("patch","automatic","42","1","line\nbreak",""),("patch","automatic","42","1","a"*1001,"")):
            with self.subTest(args=args),self.assertRaises(ValueError):c.validate_choices(*args)
        with self.assertRaises(ValueError):
            c.validate_choices("minor","patch","42","1","stable","rc",capture_only=True)

    def rewrite_archive(self):
        with zipfile.ZipFile(self.z,"w") as z:z.writestr("capture.json",json.dumps(self.bundle))
        self.meta.update(digest="sha256:"+hashlib.sha256(self.z.read_bytes()).hexdigest(),
                         size_in_bytes=self.z.stat().st_size)

    def test_capture_only_requires_exact_skipped_writer(self):
        self.bundle["capture_only"]=True
        self.bundle["audit"]["advisory_status"]="proposed"
        self.rewrite_archive()
        with self.assertRaisesRegex(ValueError,"preparation was not skipped"):self.original()
        job={**self.job,"name":"protected-version-preparation","conclusion":"skipped","id":45}
        self.jobs.append(job)
        prior,_=self.original()
        self.assertTrue(prior["capture_only"])
        for field,value in (("conclusion","success"),("run_attempt",2),("head_sha",A)):
            old=job[field];job[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.original()
            job[field]=old
        self.bundle["capture_only"]=False
        self.rewrite_archive()
        with self.assertRaisesRegex(ValueError,"not an original automatic"):self.original()

    def test_absent_and_resolved_comparisons(self):
        _,origin=self.original()
        with self.assertRaisesRegex(ValueError,"comparison is absent"):
            c.reviews_from_packet(self.plan,self.plan,pick(rc="patch"),origin,"fixture")
        current=copy.deepcopy(self.plan)
        current["decision_evidence"]["kind"]="patch"
        current["advisory_status"]="proposed"
        with self.assertRaises(ValueError):
            c.reviews_from_packet(current,current,pick("minor"),origin,"fixture")
        reviews=c.reviews_from_packet(current,current,pick("minor"),origin,"fixture",capture_only=True)
        self.assertEqual(reviews[A]["semantics"],"contract")
        current["advisory_status"]="review"
        with self.assertRaisesRegex(ValueError,"version conflict"):
            c.reviews_from_packet(current,current,pick("minor"),origin,"fixture",capture_only=True)

    def test_independent_decision_matrix(self):
        _,origin=self.original()
        current=copy.deepcopy(self.plan)
        rc={**self.e,"baseline_source":C}
        current["rc_baseline"]=release("v1.0.1-rc.1",C,2)
        current["previous_rc_delta"]={"decision_evidence":rc}
        outcomes={"patch":"patch","minor":"minor","no-release":"none","major-or-unknown":"review"}
        for stable in ("automatic",*outcomes):
            for previous in ("automatic",*outcomes):
                if stable==previous=="automatic":
                    continue
                with self.subTest(stable=stable,rc=previous):
                    reviews=c.reviews_from_packet(current,current,pick(stable,previous),origin,"fixture")
                    self.assertEqual(set(reviews),({A} if stable!="automatic" else set()) |
                                     ({C} if previous!="automatic" else set()))
                    for sha,decision in ((A,stable),(C,previous)):
                        if decision=="automatic":continue
                        comparison=p.compare_catalogs(snapshot(sha),snapshot(B))
                        self.assertEqual(p.classify(comparison,["internal/state/schema.go"],reviews[sha])["kind"],
                                         outcomes[decision])
        # A resolved stable comparison can remain automatic while RC is
        # reviewed, without applying the RC choice to the stable decision.
        current["classification"]="minor"
        current["reason"]="Previous RC delta needs review"
        current["decision_evidence"]["kind"]="minor"
        self.assertEqual(set(c.reviews_from_packet(current,current,pick(rc="patch"),origin,"fixture")),{C})
        with self.assertRaisesRegex(ValueError,"already resolved"):
            c.reviews_from_packet(current,current,pick("minor","patch"),origin,"fixture")
        self.assertEqual(set(c.reviews_from_packet(current,current,pick("minor","patch"),origin,"fixture",capture_only=True)),{A,C})
        current["reason"]="Tag or reservation exists; reconcile original intent"
        with self.assertRaisesRegex(ValueError,"version conflict"):
            c.reviews_from_packet(current,current,pick(rc="patch"),origin,"fixture",capture_only=True)
        current["reason"]="Previous RC delta needs review"
        current["previous_rc_delta"]["decision_evidence"]["baseline_source"]=A
        with self.assertRaisesRegex(ValueError,"ambiguous shared baseline"):
            c.reviews_from_packet(current,current,pick(rc="patch"),origin,"fixture")

    def test_original_invocation_and_artifact_drift(self):
        for obj,key,value in ((self.run,"run_attempt",2),(self.run,"event","push"),
                              (self.run,"status","in_progress"),(self.job,"head_sha",A),
                              (self.job,"run_attempt",2),(self.meta,"expires_at","2020-01-01T00:00:00Z")):
            old=obj[key];obj[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.original()
            obj[key]=old
        with self.assertRaises(ValueError):c.load_original(self.api,B,"rc",42,1)
        self.jobs.append(copy.deepcopy(self.job))
        with self.assertRaises(ValueError):self.original()

    def test_prepare_reuses_exact_capture_not_advisory_verdict(self):
        origin={"run_id":42,"attempt":1,"artifact_id":44,"archive_sha256":"a"*64,"packet_sha256":"b"*64}
        choices=pick("patch")
        reviews=c.reviews_from_packet(self.plan,self.plan,choices,origin,"fixture")
        e={**self.e,"kind":"patch","policy":"EXPLICIT_SOURCE_BOUND_REVIEW_V1",
           "review_sha256":p.fingerprint(reviews[A])}
        audit={**self.plan,"advisory_status":"proposed","decision_evidence":e,"classification":"patch"}
        with patch("release_review_choice.load_original",return_value=(self.bundle,origin)),patch.object(prep.planner,"plan",side_effect=[self.plan,audit]) as plan:
            b=prep.capture_bundle(Path("."),B,45,"stable",read_token="fixture",stable_choice="patch",review_run="42",review_attempt="1",stable_reason="Stable reason",actor="fixture")
        self.assertEqual(b["review_origin"]["artifact_id"],44)
        self.assertEqual(b["review_origin"]["decisions"],choices)
        self.assertEqual(plan.call_count,2)
        self.assertEqual(plan.call_args.kwargs["capture_source"](Path("."),B),snapshot(B))
        with self.assertRaises(ValueError):plan.call_args.kwargs["capture_source"](Path("."),"c"*40)
        authenticated={**audit,"status":"review","reason":"occupied"}
        with patch.object(prep.planner,"plan",return_value=authenticated):
            result=prep.plan_from_bundle(Path("."),B,45,"stable",b,Mock(),[])
        self.assertEqual(result["status"],"review")
        self.assertEqual(result["review_origin"],b["review_origin"])
        for mutate in (lambda x:x.update(capture_only=True),lambda x:x.update(review_origin=None),
                       lambda x:x["review_origin"].update(run_id=45),
                       lambda x:x["review_origin"]["decisions"]["stable"].update(reason="different"),
                       lambda x:x["audit"]["stable_baseline"].update(id=999)):
            bad=copy.deepcopy(b);mutate(bad)
            with patch.object(prep.planner,"plan",return_value=authenticated),self.assertRaises(ValueError):
                prep.plan_from_bundle(Path("."),B,45,"stable",bad,Mock(),[])


class RealTreeChoiceTests(unittest.TestCase):
    """Real Git path/blob/mode delta and real planner; only remote inventory and
    the raw-wire catalog fixture are substituted. Never touch publication."""
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        def git(*args):
            return subprocess.check_output(["git","-C",str(self.root),*args],stderr=subprocess.DEVNULL).decode().strip()
        git("init","-q");git("config","user.email","fixture@example.invalid");git("config","user.name","fixture")
        (self.root/"VERSION").write_text("1.0.2\n")
        (self.root/"internal/state").mkdir(parents=True)
        (self.root/"internal/state/schema.go").write_text("old\n")
        git("add",".");git("commit","-qm","Stable")
        self.a=git("rev-parse","HEAD")
        (self.root/"VERSION").write_text("1.1.0\n")
        (self.root/"internal/state/schema.go").write_text("new\n")
        git("add",".");git("commit","-qm","RC")
        self.b=git("rev-parse","HEAD")
        (self.root/"release-licenses").mkdir()
        (self.root/"release-licenses/LICENSES.txt").write_text("Notices\n")
        git("add",".");git("commit","-qm","Candidate")
        self.c=git("rev-parse","HEAD")
        self.captures={self.a:snapshot(self.a),self.b:snapshot(self.b),self.c:snapshot(self.c)}
        for sha in (self.b,self.c):
            self.captures[sha]["tools"][0]["description"]="new contract"
        self.releases=[release("v1.0.2",self.a,11),release("v1.1.0-rc.1",self.b,12)]
        self.api=Mock()
        self.origin={"run_id":42,"attempt":1,"artifact_id":44,"archive_sha256":"a"*64,"packet_sha256":"b"*64}
        self.refs={}
        def inventory(api,refs,reservations):
            return copy.deepcopy(self.releases),[x["tag"] for x in self.releases]+list(reservations)
        for pt in (patch.object(prep.planner,"remote_refs",return_value=self.refs),
                   patch.object(prep.planner,"inventory",side_effect=inventory),
                   patch.object(prep.planner,"verify_baseline"),
                   patch.object(prep.planner,"capture",side_effect=lambda root,sha:copy.deepcopy(self.captures[sha])),
                   patch.object(prep.planner,"Github",return_value=self.api)):
            self.addCleanup(pt.stop);pt.start()

    def capture(self,channel="stable",candidate=None,capture_only=False):
        return prep.capture_bundle(self.root,candidate or self.c,42,channel,capture_only=capture_only)

    def review(self,prior,stable="minor",rc="patch"):
        with patch.object(c,"load_original",return_value=(prior,self.origin)):
            return prep.capture_bundle(self.root,prior["source"],45,prior["channel"],read_token="fixture",
                                      stable_choice=stable,rc_choice=rc,review_run="42",review_attempt="1",
                                      stable_reason="Stable reason" if stable!="automatic" else "",
                                      rc_reason="RC reason" if rc!="automatic" else "",actor="fixture")

    def authenticated(self,bundle,reservations=()):
        return prep.plan_from_bundle(self.root,bundle["source"],bundle["run_id"],bundle["channel"],
                                     bundle,self.api,list(reservations))

    def test_mixed_historical_equivalence_and_no_recapture(self):
        for channel,tag in (("stable","v1.1.0"),("rc","v1.1.0-rc.2")):
            automatic=self.capture(channel)
            self.assertEqual(automatic["audit"]["classification"],"minor")
            self.assertEqual(automatic["audit"]["previous_rc_delta"]["kind"],"patch")
            self.assertEqual(self.authenticated(automatic)["tag"],tag)
            with self.assertRaisesRegex(ValueError,"not an eligible automatic capture"):
                self.review(automatic)
            prior=self.capture(channel,capture_only=True)
            with patch.object(prep.planner,"capture",side_effect=AssertionError("unexpected catalog rebuild")):
                bundle=self.review(prior)
                result=self.authenticated(bundle)
                self.assertEqual(result["status"],"proposed")
                self.assertEqual((result["classification"],result["previous_rc_delta"]["kind"],result["tag"]),("minor","patch",tag))
                self.assertEqual(self.authenticated(bundle,[tag])["status"],"review")
            self.assertEqual(set(bundle["reviews"]),{self.a,self.b})
            self.assertEqual(bundle["reviews"][self.a]["reason"],"Stable reason")
            self.assertEqual(bundle["reviews"][self.b]["reason"],"RC reason")

    def test_automatic_summary_and_source_bound_major_refusal(self):
        prior=self.capture(capture_only=True)
        summary=c.summary(prior["audit"])
        self.assertIn("Classification: minor",summary)
        self.assertIn("Classification: patch",summary)
        self.assertIn("additional product-gate review remain separate",summary)
        self.assertIn("internal/state/schema.go",summary)
        result=self.authenticated(self.review(prior,stable="major-or-unknown",rc="automatic"))
        self.assertEqual(result["status"],"review")
        self.assertNotIn("version_pr",result)

    def test_partial_automatic_major_and_conflict(self):
        prior=self.capture(capture_only=True)
        self.assertEqual(self.authenticated(self.review(prior,rc="automatic"))["status"],"proposed")
        self.assertEqual(self.authenticated(self.review(prior,rc="major-or-unknown"))["status"],"review")
        with self.assertRaises(ValueError):self.review(prior,stable="patch")
        with self.assertRaises(ValueError):self.review(prior,stable="no-release")

    def test_rc_no_release_and_exact_promotion(self):
        self.assertEqual(self.authenticated(self.review(self.capture("rc",capture_only=True),rc="no-release"))["status"],"no_release")
        prior=self.capture(candidate=self.b,capture_only=True)
        self.assertEqual(prior["audit"]["advisory_status"],"proposed")
        with self.assertRaisesRegex(ValueError,"comparison is absent"):self.review(prior)
        self.assertEqual(self.authenticated(self.review(prior,rc="automatic"))["tag"],"v1.1.0")

    def test_baseline_identity_drift_and_capture_only_never_writes(self):
        prior=self.capture(capture_only=True)
        with self.assertRaisesRegex(ValueError,"capture-only"):self.authenticated(prior)
        bundle=self.review(prior)
        self.releases[1]["id"]=99
        with self.assertRaisesRegex(ValueError,"comparison changed"):self.authenticated(bundle)
        with self.assertRaisesRegex(ValueError,"packet changed"):self.review(prior)

    def test_review_map_and_delta_tampering(self):
        bundle=self.review(self.capture(capture_only=True))
        for mutate in (lambda x:x["reviews"][self.a].update(reason="unbound"),
                       lambda x:x["reviews"][self.b].update(paths_sha256="0"*64),
                       lambda x:x["audit"]["decision_evidence"].update(delta_sha256="0"*64),
                       lambda x:x["review_origin"]["decisions"].pop("rc"),
                       lambda x:x["review_origin"].update(archive_sha256="0"*64)):
            bad=copy.deepcopy(bundle);mutate(bad)
            with self.assertRaises(ValueError):self.authenticated(bad)
        self.assertEqual(self.authenticated(bundle)["tag"],"v1.1.0")

    def test_no_rc_rejects_rc_review(self):
        self.releases=self.releases[:1]
        prior=self.capture(capture_only=True)
        with self.assertRaisesRegex(ValueError,"comparison is absent"):self.review(prior)
        self.assertEqual(self.authenticated(self.review(prior,rc="automatic"))["tag"],"v1.1.0")


if __name__=="__main__":unittest.main()
