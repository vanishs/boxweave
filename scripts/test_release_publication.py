"""Publication model with original journal and deterministic failure injection.

No GitHub writes, and no simulated approval is a real authorization.
"""
from __future__ import annotations

import copy
from pathlib import Path
import unittest
from unittest.mock import patch

import release_acceptance as acceptance
import release_candidate as candidate
import release_intent as intent
import release_notes as notes
import release_publication as pub
import release_version_plan as policy
import test_release_prepared_evidence as ev
import test_release_candidate as cf
from release_intent_remote_store import RemoteStore
from test_release_intent_remote_store import GitFixture


class API:
    def __init__(self, source, files):
        self.head=source
        self.tag=None
        self.release=None
        self.latest=21
        self.files=files
        self.payloads={}
        self.calls=[]
        self.lost=None
        self.public_bad=False
        self.wrong_latest=False
        self.allowed=True

    def effect(self,name):
        self.calls.append(name)
        if self.lost==name:
            self.lost=None
            raise ConnectionError("lost response")

    def require_authorized(self,approval):
        policy.require(self.allowed,"not authorized")

    def verify_accepted_candidate(self,report,directory,root):
        policy.require(not getattr(self,"bad_candidate",False),"original candidate not verified")

    def protected_head(self): return self.head
    def authenticated_latest_id(self): return self.latest
    def latest_id(self): return self.authenticated_latest_id()
    def find_release(self,tag): return copy.deepcopy(self.release)
    def read_tag(self,tag): return self.tag

    def create_tag(self,tag,source):
        assert self.tag is None
        self.tag=source
        self.effect("tag")

    def create_draft(self,tag,source,body,prerelease):
        assert self.release is None
        self.release={"id":42,"tag_name":tag,"target_commitish":source,
                      "name":"BoxWeave "+tag,"draft":True,"prerelease":prerelease,
                      "body":body,"assets":[]}
        self.effect("draft")

    def add(self,name,raw,state="uploaded"):
        aid=max([100,*self.payloads])+1
        self.payloads[aid]=raw
        self.release["assets"].append({"id":aid,"name":name,"size":len(raw),"state":state})
        return aid

    def asset_bytes(self,aid): return self.payloads[aid]

    def delete_starter(self,rid,aid):
        assert rid==42 and self.release["draft"] and self.payloads[aid]==b""
        self.release["assets"]=[x for x in self.release["assets"] if x["id"]!=aid]
        del self.payloads[aid]
        self.effect("delete")

    def upload(self,rid,path):
        assert rid==42 and self.release["draft"]
        assert path.name not in {x["name"] for x in self.release["assets"]}
        self.add(path.name,path.read_bytes())
        self.effect("upload")

    def publish_draft(self,rid,make_latest):
        assert rid==42 and self.release["draft"] and len(self.release["assets"])==6
        self.release["draft"]=False
        if make_latest and not self.wrong_latest:
            self.latest=42
        self.effect("publish")

    def public_release(self,tag):
        assert not self.release["draft"]
        return copy.deepcopy(self.release)

    def public_tag(self,tag): return self.tag

    def public_bytes(self,tag,name):
        if self.public_bad:
            return b"wrong"
        return self.payloads[next(x["id"] for x in self.release["assets"] if x["name"]==name)]


class PublicationTests(unittest.TestCase):
    def setUp(self):
        fixture=ev.PreparedEvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f=fixture
        self.source=fixture.claim["source"]
        self.tag=fixture.claim["tag"]
        self.directory=fixture.x.assets
        self.root=cf.ROOT
        self.store=RemoteStore(GitFixture())
        base={"id":21,"tag":"v1.0.0","draft":False,"prerelease":False,
              "source":"b"*40,"manifest_sha256":"f"*64}
        core,_=policy.parse_tag(self.tag)
        # Use actual candidate fixture tag/core (not a real release proposal).
        plan={"status":"proposed","inventory_scope":"authenticated","candidate_source":self.source,
              "tag":self.tag,"version":policy.core_tag(core)[1:],"channel":"rc",
              "binary_version":self.tag[1:],"version_change":False,"classification":"minor",
              "reason":"Reviewed exact MCP contract change","paths":["internal/control/box_tools.go"],
              "stable_baseline":base,"rc_baseline":None,
              "contract_changes":[{"collection":"tools","identity":"box_list","change":"modified","fields":["description"]}],
              "compatibility":"MCP changes may break integrations","refresh":"recommended"}
        if getattr(self,"automatic_rc_fixture",False):
            plan.update(contract_changes=[],baseline_fingerprint="a"*64,candidate_fingerprint="a"*64,
                        classification="patch",reason="Fixture narrow controller delta")
        plan["paths_sha256"]=policy.fingerprint(plan["paths"])
        row=intent.admit(self.store,plan,run_id=11,actor="fixture")
        claim={**fixture.claim,"intent_id":row["intent_id"],"plan_sha256":row["plan_sha256"]}
        self.row=intent.transition(self.store,row,"SOURCE_READY",merged_source=self.source,candidate_build=claim)
        seal=copy.deepcopy(fixture.seal)
        seal.update(build_claim=claim,intent_id=row["intent_id"])
        cross=fixture.collect()
        cross.update(claim=claim,seal_sha256=policy.fingerprint(seal))
        for x in cross["lanes"]:
            x["receipt"].update(claim=claim,seal_sha256=policy.fingerprint(seal))
        from release_seal_journal import bind
        self.row=bind(self.store,claim,policy.fingerprint(seal))
        self.report=acceptance.report(claim,seal,cross,{"source":self.source,"app_id":15368,"check_id":1,"conclusion":"success"})
        self.approval={"intent_id":row["intent_id"],"plan_sha256":row["plan_sha256"],
                       "acceptance_sha256":policy.fingerprint(self.report),
                       "additional_gates_verified":True,"evidence":["fixture-only"],
                       "approved_by":"fixture"}
        self.prs=[{"number":220,"base_ref":"v1","merged":True,
                   "merge_commit_sha":self.source,"title":"Improve box_list [test]"}]
        self.api=API(self.source,seal["assets"]["files"])

    def begin(self):
        self.row=pub.begin(self.store,self.api,self.row,self.report,self.prs,self.approval,self.directory,self.root)

    def step(self):
        self.row=pub.advance(self.store,self.api,self.row,self.directory,self.root,self.approval)

    def until(self,stage):
        for _ in range(15):
            if self.row.get("publication_stage")==stage:
                return
            self.step()
        self.fail("did not reach "+stage)

    def reload(self):
        self.store=RemoteStore(self.store.http)
        self.row=self.store.get(self.row["intent_id"])

    def test_anonymous_limit_does_not_block_previsibility_and_readback_recovers(self):
        # A public observation failure after PATCH must not grant PUBLISHED
        # or repeat any original mutation. All earlier guards use auth.
        with patch.object(self.api,"latest_id",side_effect=ConnectionError("anonymous limit")) as public:
            self.begin()
            self.until("VISIBILITY_PENDING")
            public.assert_not_called()
            with self.assertRaisesRegex(ConnectionError,"anonymous limit"):
                self.step()
            self.assertEqual(public.call_count,1)
        self.reload()
        self.assertEqual(self.row["publication_stage"],"VISIBILITY_PENDING")
        self.assertFalse(self.api.release["draft"])
        calls=list(self.api.calls)
        self.step()
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls,calls)

    def test_authenticated_latest_drift_still_blocks_effects(self):
        self.begin()
        self.api.latest=99
        with self.assertRaisesRegex(ValueError,"stable Latest changed before visibility"):
            self.step()
        self.assertEqual(self.api.calls,[])

    def test_rc_notes_and_exact_public_readback(self):
        self.begin()
        self.assertIn("MCP client rediscovery",self.row["publication"]["notes"])
        self.assertIn("https://github.com/vanishs/boxweave/pull/220",self.row["publication"]["notes"])
        self.assertIn("Improve box\\_list \\[test\\]",self.row["publication"]["notes"])
        self.until("PUBLISHED")
        self.assertEqual(self.api.latest,21)
        self.assertEqual(self.api.calls,["tag","draft",*["upload"]*6,"publish"])
        self.api.head="c"*40
        self.api.latest=99
        self.api.allowed=False
        self.assertEqual(pub.reconcile(self.store,self.api,self.row),self.row)
        self.assertEqual(len(self.api.calls),9)

    def test_lost_each_mutation_recovers_without_repeating(self):
        self.begin()
        for stage,effect in (("TAG_PENDING","tag"),("DRAFT_PENDING","draft"),("UPLOAD_PENDING","upload")):
            self.until(stage)
            self.api.lost=effect
            with self.assertRaises(ConnectionError):
                self.step()
            self.reload()
            self.step()
        self.until("VISIBILITY_PENDING")
        self.api.lost="publish"
        with self.assertRaises(ConnectionError):
            self.step()
        self.api.head="c"*40
        self.api.allowed=False
        self.reload()
        self.row=pub.reconcile(self.store,self.api,self.row)
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls,["tag","draft",*["upload"]*6,"publish"])

    def test_draft_and_visibility_delayed_reads_do_not_repeat_writes(self):
        self.begin()
        self.until("DRAFT_PENDING")
        find=self.api.find_release
        misses=2
        def lagged(tag):
            nonlocal misses
            if self.api.release and misses:
                misses-=1
                return None
            return find(tag)
        with patch.object(self.api,"find_release",side_effect=lagged),patch.object(pub.time,"sleep") as sleep:
            self.step()
            self.assertEqual(sleep.call_count,2)
        self.assertEqual(self.row["publication_stage"],"UPLOAD_PENDING")
        self.until("VISIBILITY_PENDING")
        before=copy.deepcopy(self.api.release)
        stale=2
        def lagged_visibility(tag):
            nonlocal stale
            if not self.api.release["draft"] and stale:
                stale-=1
                return before
            return find(tag)
        public=self.api.public_release
        misses=2
        def lagged_public(tag):
            nonlocal misses
            if misses:
                misses-=1
                return None
            return public(tag)
        with patch.object(self.api,"find_release",side_effect=lagged_visibility),patch.object(self.api,"public_release",side_effect=lagged_public),patch.object(pub.time,"sleep") as sleep:
            self.step()
            self.assertEqual(sleep.call_count,4)
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls,["tag","draft",*["upload"]*6,"publish"])

    def test_bounded_draft_readback_exhaustion_preserves_original(self):
        self.begin()
        self.until("DRAFT_PENDING")
        with patch.object(self.api,"find_release",return_value=None),patch.object(pub.time,"sleep") as sleep:
            with self.assertRaisesRegex(pub.ObservationPending,"draft creation readback pending"):
                self.step()
            self.assertEqual(sleep.call_count,4)
        self.reload()
        self.step()
        self.assertEqual(self.row["publication_stage"],"UPLOAD_PENDING")
        self.assertEqual(self.api.calls.count("draft"),1)

    def test_public_conflict_is_never_retried(self):
        self.begin()
        self.until("VISIBILITY_PENDING")
        public=self.api.public_release
        def foreign(tag):
            value=public(tag)
            value["body"]="foreign"
            return value
        with patch.object(self.api,"public_release",side_effect=foreign) as read,patch.object(pub.time,"sleep") as sleep:
            with self.assertRaisesRegex(ValueError,"foreign or changed release: body"):
                self.step()
            self.assertEqual(read.call_count,1)
            sleep.assert_not_called()
        self.reload()
        self.step()
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls.count("publish"),1)

    def test_latest_known_transition_is_bounded_and_foreign_is_not_retried(self):
        row={"state":"PUBLISHING","release_id":42}
        value={"previous_latest_id":21,"prerelease":False}
        with patch.object(self.api,"latest_id",side_effect=[21,pub.LatestDisagreement(42,21),42]),patch.object(pub.time,"sleep") as sleep:
            pub.verify_latest(self.api,row,value)
            self.assertEqual(sleep.call_count,2)
        with patch.object(self.api,"latest_id",side_effect=pub.LatestDisagreement(42,99)),patch.object(pub.time,"sleep") as sleep:
            with self.assertRaises(pub.LatestDisagreement):
                pub.verify_latest(self.api,row,value)
            sleep.assert_not_called()

    def test_existing_tag_source_authority_not_target_commitish(self):
        self.begin()
        self.until("DRAFT_PENDING")
        self.api.create_draft(self.tag,self.source,self.row["publication"]["notes"],True)
        # GitHub may return its default branch when target_commitish is ignored.
        self.api.release["target_commitish"]="v1"
        self.step()
        self.assertEqual(self.row["publication_stage"],"UPLOAD_PENDING")
        self.until("VISIBILITY_PENDING")
        self.api.tag="c"*40
        with self.assertRaisesRegex(ValueError,"tag/source mismatch"):
            self.step()
        self.api.tag=self.source
        self.step()
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls.count("draft"),1)
        self.assertEqual(self.api.calls.count("publish"),1)

    def test_unapproved_and_foreign_tag(self):
        self.approval["additional_gates_verified"]=False
        with self.assertRaises(ValueError):
            self.begin()
        self.approval["additional_gates_verified"]=True
        self.api.tag=self.source
        with self.assertRaisesRegex(ValueError,"foreign pre-existing"):
            self.begin()
        self.assertEqual(self.api.calls,[])

    def test_unverified_original_and_baseline_drift(self):
        self.api.bad_candidate=True
        with self.assertRaisesRegex(ValueError,"original candidate"):
            self.begin()
        self.api.bad_candidate=False
        self.api.latest=99
        with self.assertRaisesRegex(ValueError,"Latest differs"):
            self.begin()
        self.assertEqual(self.api.calls,[])

    def test_foreign_draft_and_wrong_label(self):
        self.begin()
        self.until("DRAFT_PENDING")
        self.api.create_draft(self.tag,self.source,"foreign",True)
        with self.assertRaisesRegex(ValueError,"foreign or changed"):
            self.step()
        self.api.release["body"]=self.row["publication"]["notes"]
        self.api.release["prerelease"]=False
        with self.assertRaisesRegex(ValueError,"foreign or changed"):
            self.step()
        self.assertNotIn("upload",self.api.calls)

    def test_starter_and_corrupt_draft(self):
        self.begin()
        self.until("UPLOAD_PENDING")
        self.api.add("install.sh",b"","starter")
        self.api.lost="delete"
        with self.assertRaises(ConnectionError):
            self.step()
        self.reload()
        self.step()
        self.until("VISIBILITY_PENDING")
        self.assertEqual(self.api.calls.count("delete"),1)
        aid=self.api.release["assets"][0]["id"]
        self.api.payloads[aid]=b"bad"
        with self.assertRaisesRegex(ValueError,"remote asset bytes mismatch"):
            self.step()
        self.assertNotIn("publish",self.api.calls)

    def test_head_and_latest_drift_before_visibility(self):
        self.begin()
        self.until("VISIBILITY_PENDING")
        self.api.head="c"*40
        with self.assertRaisesRegex(ValueError,"protected v1 advanced"):
            self.step()
        self.api.head=self.source
        self.api.latest=99
        with self.assertRaisesRegex(ValueError,"Latest changed"):
            self.step()
        self.assertNotIn("publish",self.api.calls)

    def test_public_failure_not_republish(self):
        self.begin()
        self.until("VISIBILITY_PENDING")
        self.api.public_bad=True
        with self.assertRaisesRegex(ValueError,"remote asset bytes mismatch"):
            self.step()
        self.assertEqual(self.row["publication_stage"],"VISIBILITY_PENDING")
        self.api.public_bad=False
        self.reload()
        self.step()
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls.count("publish"),1)

    def test_stale_record_and_tag_replacement(self):
        old=self.row
        self.begin()
        with self.assertRaisesRegex(ValueError,"stale publication"):
            pub.begin(self.store,self.api,old,self.report,self.prs,self.approval,self.directory,self.root)
        self.until("DRAFT_PENDING")
        self.api.tag="c"*40
        with self.assertRaisesRegex(ValueError,"tag/source mismatch"):
            self.step()

    def test_stable_latest_policy(self):
        # Use the existing RC fixture's exact files reassembled with a stable tag.
        from v1_release_manifest import assemble
        new_tag=self.tag.split("-rc.")[0]
        for arch in ("amd64","arm64"):
            (self.directory/f"boxweave-{self.tag}-linux-{arch}").rename(self.directory/f"boxweave-{new_tag}-linux-{arch}")
        for name in ("release.json","SHA256SUMS","install.sh","uninstall.sh"):
            (self.directory/name).unlink()
        assemble(self.directory,new_tag,self.source,self.root/"install.sh")
        plan={**self.row["plan"],"tag":new_tag,"binary_version":new_tag[1:],"channel":"stable"}
        row=intent.admit(self.store,plan,run_id=12,actor="fixture")
        claim={**self.row["candidate_build"],"intent_id":row["intent_id"],
               "plan_sha256":row["plan_sha256"],"tag":new_tag}
        self.row=intent.transition(self.store,row,"SOURCE_READY",merged_source=self.source,candidate_build=claim)
        seal=copy.deepcopy(self.report["candidate"])
        seal.update(build_claim=claim,intent_id=row["intent_id"],
                    assets=candidate.asset_identity(self.directory,new_tag,self.source,self.root))
        for arch in ("amd64","arm64"):
            seal["architecture_origins"][arch]["binary"]=seal["assets"]["files"][f"boxweave-{new_tag}-linux-{arch}"]
        cross=copy.deepcopy(self.report["native"])
        cross.update(claim=claim,seal_sha256=policy.fingerprint(seal))
        for x in cross["lanes"]:
            x["receipt"].update(claim=claim,seal_sha256=policy.fingerprint(seal))
        from release_seal_journal import bind
        self.row=bind(self.store,claim,policy.fingerprint(seal))
        self.report=acceptance.report(claim,seal,cross,self.report["quality"])
        self.approval.update(intent_id=row["intent_id"],plan_sha256=row["plan_sha256"],
                             acceptance_sha256=policy.fingerprint(self.report))
        self.begin()
        self.until("VISIBILITY_PENDING")
        self.api.wrong_latest=True
        with patch.object(pub.time,"sleep"),self.assertRaisesRegex(ValueError,"Latest policy"):
            self.step()
        self.api.latest=42
        self.reload()
        self.step()
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls.count("publish"),1)


if __name__=="__main__":
    unittest.main()
