"""Lightweight RC: retained artifacts, authorization and publication transaction fixtures.

No GitHub mutations or real approval credentials.
"""
from contextlib import nullcontext
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import release_artifact_fetch as fetch
import release_build_claim as build
import release_candidate as candidate
import release_intent as intent
import release_native_approval as approval
import release_publication as pub
import release_rc_distribution as rc
import release_rc_source as source
import release_version_plan as policy
from release_repository import PRODUCTION
from release_seal_journal import bind
from release_intent_remote_store import RemoteStore
from test_release_intent_remote_store import GitFixture
import test_release_prepared_artifacts as artifacts
import test_release_native_approval as native
import test_release_publication as publication
import test_release_candidate as fixture


class RCDistributionTests(unittest.TestCase):
    def setUp(self):
        a=artifacts.PreparedArtifactTests()
        a.setUp()
        self.addCleanup(a.doCleanups)
        self.a=a
        self.root=fixture.ROOT
        self.tag=a.claim["tag"]
        self.source=a.claim["source"]
        core=policy.core_tag(policy.parse_tag(self.tag)[0])[1:]
        origin={"format":1,"kind":"branch","repository":PRODUCTION.plan_identity(),
                "ref":"refs/heads/feat/topic","source":self.source,
                "controller_source":a.claim["dispatch_source"],"lineage_anchor":source.V1_LINEAGE_ANCHOR,
                "pr":{"number":42,"base_source":a.claim["dispatch_source"]}}
        self.base={"id":21,"tag":"v1.0.0","draft":False,"prerelease":False,
                   "source":"b"*40,"manifest_sha256":"f"*64}
        plan={"status":"proposed","inventory_scope":"authenticated","candidate_source":self.source,
              "tag":self.tag,"version":core,"channel":"rc","binary_version":self.tag[1:],
              "version_change":False,"version_mode":"rc-tag-only-v1","rc_origin":origin,
              "source_version":core,"classification":"patch","reason":"Fixture branch test",
              "paths":["internal/control/box_tools.go"],"stable_baseline":self.base,"rc_baseline":None,
              "contract_changes":[],"compatibility":"compatible","refresh":"not-needed"}
        plan["paths_sha256"]=policy.fingerprint(plan["paths"])
        self.store=RemoteStore(GitFixture())
        row=intent.admit(self.store,plan,run_id=11,actor="fixture")
        row=intent.transition(self.store,row,"SOURCE_READY",merged_source=self.source)
        self.claim,new=build.bind(self.store,{"state":"SOURCE_READY","intent_id":row["intent_id"],
            "plan_sha256":row["plan_sha256"],"prepared_source":self.source,"tag":self.tag},11,1,a.claim["dispatch_source"])
        self.assertTrue(new)
        a.claim=self.claim
        for item,arch in zip(a.artifacts,("amd64","arm64",None)):
            item["name"]=build.artifact_name(self.claim,arch)
        self.seal=a.acquire()
        self.row=bind(self.store,self.claim,policy.fingerprint(self.seal))
        self.report=rc.report(self.claim,self.seal)
        self.api=publication.API(self.source,self.seal["assets"]["files"])

    def review(self,automatic=False):
        n=native.NativeReviewTests()
        n.setUp()
        self.addCleanup(n.doCleanups)
        n.f.row=self.row
        n.f.api=self.api
        n.f.report=self.report
        if automatic:
            n.env["BOXWEAVE_RELEASE_LIGHTWEIGHT_RC_AUTOMATIC"]="true"
            n.env["BW_PUBLICATION_ENVIRONMENT"]=approval.AUTO_ENVIRONMENT
        with patch.object(rc,"review_report",return_value=self.report):
            packet=n.make()
        if automatic:
            n.history=[]
        self.assertEqual(packet["scope"],"EXACT_RC_DISTRIBUTION_REVIEW_NOT_AUTHORIZATION")
        self.assertFalse(packet["publication_authorized"])
        self.assertEqual(packet["coverage"]["native_lifecycle_n2_s25"],"NOT_RUN")
        auth,proof,recheck=n.verify()
        recheck()
        self.assertTrue(auth["distribution_only_verified"])
        self.assertFalse(auth["additional_gates_verified"])
        self.assertEqual(proof["format"],4 if automatic else 2)
        return auth

    def test_allocated_rc_core_may_differ_from_tracked_version(self):
        from v1_release_manifest import assemble
        from v1_stable_gate import verify_candidate_assets
        core,_=policy.parse_tag(self.tag)
        allocated=policy.core_tag((core[0],core[1],core[2]+1))+"-rc.1"
        output=self.a.x.d/"allocated"
        output.mkdir()
        for arch in ("amd64","arm64"):
            (output/f"boxweave-{allocated}-linux-{arch}").write_bytes(
                (self.a.x.assets/f"boxweave-{self.tag}-linux-{arch}").read_bytes())
        assemble(output,allocated,self.source,self.root/"install.sh",root=self.root)
        self.assertTrue(verify_candidate_assets(output,allocated,self.source,self.root,
                        source_version=self.claim["source_version"]))
        with self.assertRaisesRegex(ValueError,"VERSION mismatch"):
            verify_candidate_assets(output,allocated,self.source,self.root)
        with self.assertRaisesRegex(ValueError,"invalid tag-only RC VERSION"):
            verify_candidate_assets(output,policy.core_tag(core),self.source,self.root,
                                    source_version=self.claim["source_version"])

    def test_exact_report_is_not_stable_acceptance(self):
        self.assertEqual(pub.checked_report(self.row,self.report),self.seal)
        self.assertEqual(self.report["coverage"]["full_source_regression"],"NOT_RUN")
        wrong=copy.deepcopy(self.report)
        wrong["coverage"]["stable_qualification"]="PASS"
        with self.assertRaises(ValueError):
            pub.checked_report(self.row,wrong)
        import release_acceptance
        with self.assertRaises(ValueError):
            release_acceptance.report(self.claim,self.seal,{}, {})
        tampered=copy.deepcopy(self.seal)
        tampered["architecture_origins"]["arm64"]["binary"]["sha256"]="f"*64
        with self.assertRaises(ValueError):
            rc.report(self.claim,tampered)

    def test_review_reads_small_original_seal_or_bound_package(self):
        a=self.a
        path=a.x.d/"seal.zip"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("prepared-seal.json",json.dumps(self.seal))
        a.add(4,None,path,"verify-original-prepared-candidate")
        a.jobs[-1]["steps"][0]["name"]="Verify original package and both architecture producer archives"
        a.artifacts[-1]["name"]="prepared-candidate-seal-11-1"
        a.api.reset_mock()
        self.assertEqual(rc.review_report(a.api,self.row,self.root,self.api,{}),self.report)
        a.api.archive.assert_called_once()
        self.assertEqual(a.api.archive.call_args.args[0],204)
        a.artifacts.pop()
        a.api.reset_mock()
        with patch.object(rc,"candidate_data",return_value=nullcontext(self.root)):
            self.assertEqual(rc.review_report(a.api,self.row,self.root,self.api,{}),self.report)
        a.api.archive.assert_called_once()
        self.assertEqual(a.api.archive.call_args.args[0],203)

    def test_manual_publication_and_public_rate_limit_recovery(self):
        auth=self.review()
        row=pub.begin(self.store,self.api,self.row,self.report,[],auth,self.a.x.assets,self.root)
        def advance(row):
            return pub.advance(self.store,self.api,row,self.a.x.assets,self.root,auth)
        for _ in range(20):
            if row["publication_stage"]=="VISIBILITY_PENDING":
                break
            row=advance(row)
        self.assertEqual(row["publication_stage"],"VISIBILITY_PENDING")
        from release_publication_http import HttpFailure
        with patch.object(self.api,"public_release",side_effect=HttpFailure("GET",403,rate_limited=True)):
            with self.assertRaises(HttpFailure):
                advance(row)
        row=self.store.get(row["intent_id"])
        self.assertEqual(row["state"],"PUBLISHING")
        self.assertFalse(self.api.release["draft"])
        self.assertTrue(self.api.release["prerelease"])
        self.assertEqual(self.api.latest,21)
        record={"id":42,"tag":self.tag,"draft":False,"prerelease":True,
                "source":self.source,"manifest_sha256":self.seal["assets"]["manifest_sha256"]}
        journal=lambda row:{"format":1,"intents":{row["intent_id"]:row}}
        with self.assertRaisesRegex(ValueError,"needs original reconciliation"):
            source.branch_release_tags(journal(row),[self.base,record])
        effects=list(self.api.calls)
        published=pub.reconcile(self.store,self.api,row)
        self.assertEqual(self.api.calls,effects)
        self.assertEqual(published["state"],"PUBLISHED")
        self.assertEqual(published["closeout"],{"format":1,"stage":"COMPLETE","scope":"RC_NO_STABLE_MUTATION"})
        self.assertEqual(source.branch_release_tags(journal(published),[self.base,record]),{self.tag})
        with self.assertRaises(ValueError):
            source.branch_release_tags(journal(published),[self.base,{**record,"source":"e"*40}])
        with self.assertRaises(ValueError):
            source.branch_release_tags(journal(published),[self.base])

    def test_explicit_automatic_distribution_policy(self):
        auth=self.review(automatic=True)
        row=pub.begin(self.store,self.api,self.row,self.report,[],auth,self.a.x.assets,self.root)
        for _ in range(20):
            if row["state"]=="PUBLISHED":
                break
            row=pub.advance(self.store,self.api,row,self.a.x.assets,self.root,auth)
        self.assertEqual(row["state"],"PUBLISHED")
        self.assertEqual(self.api.latest,21)
        self.assertEqual(row["closeout"]["scope"],"RC_NO_STABLE_MUTATION")


class DataOnlyTests(unittest.TestCase):
    def test_privileged_snapshot_contains_only_fixed_regular_files(self):
        paths=("VERSION","go.mod","LICENSE","install.sh","scripts/uninstall_core.py",
               "release-licenses/LICENSES.txt","release-licenses/inventory.json")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def git(*args):
                return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.DEVNULL).decode().strip()
            git("init","-q")
            git("config","user.email","fixture@example.invalid")
            git("config","user.name","fixture")
            for name in paths:
                target=root/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes((fixture.ROOT/name).read_bytes())
            (root/"candidate-only.py").write_text("raise RuntimeError('must not execute')\n")
            # Generated install.sh remains sufficient for the older fixed
            # data-only packager; the importable core is not a new input.
            (root/"scripts/install_core.py").write_bytes(
                (fixture.ROOT/"scripts/install_core.py").read_bytes())
            git("add",".")
            git("commit","-qm","fixture")
            row={"merged_source":git("rev-parse","HEAD"),"plan":{"source_version":(root/"VERSION").read_text().strip()}}
            with patch.object(rc,"controller_context"):
                with rc.candidate_data(root,row,None,{}) as data:
                    self.assertEqual({p.relative_to(data).as_posix() for p in data.rglob("*") if p.is_file()},
                                     set(paths)|{".git"})
                    for name in paths:
                        self.assertEqual((data/name).read_bytes(),(root/name).read_bytes())
                self.assertFalse(data.exists())
                (root/"install.sh").unlink()
                (root/"install.sh").symlink_to("candidate-only.py")
                git("add","install.sh")
                git("commit","-qm","symlink")
                row["merged_source"]=git("rev-parse","HEAD")
                with self.assertRaisesRegex(ValueError,"invalid RC source data entry"):
                    with rc.candidate_data(root,row,None,{}):
                        self.fail("accepted symlink")


if __name__=="__main__":
    unittest.main()
