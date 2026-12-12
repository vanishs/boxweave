"""Publication model with original journal and deterministic failure injection.

No GitHub writes, and no simulated approval is a real authorization.
"""
from __future__ import annotations

import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import urllib.error
import urllib.parse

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
    def require_candidate_source(self,source):
        policy.require(self.head==source,"protected v1 advanced")
    def authenticated_latest_id(self): return self.latest
    def latest_id(self): return self.authenticated_latest_id()
    def find_release(self,tag): return copy.deepcopy(self.release)
    def read_tag(self,tag): return self.tag
    def recorded_tag(self,tag): return self.tag
    def release_by_id(self,rid):
        policy.require(self.release is not None and self.release["id"]==rid,"missing release identity")
        return copy.deepcopy(self.release)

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
        assert rid==42 and self.release["draft"] and len(self.release["assets"])==7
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

    def test_authenticated_asset_cache_keeps_independent_public_proof(self):
        from release_publication_http import Publisher
        raw=b"fixture"
        digest=candidate.sha(raw)
        expected={"size":len(raw),"sha256":digest}
        value={"tag":self.tag,"files":{"fixture":expected}}
        meta={"id":101,"name":"fixture","state":"uploaded","size":len(raw),
              "digest":"sha256:"+digest,"created_at":"original","updated_at":"original"}
        http=Mock()
        http.asset.return_value=raw
        http.public_asset.return_value=raw
        api=Publisher(http,None,None)
        for _ in range(7):
            pub.verify_assets(api,{"fixture":meta},value)
        self.assertEqual(http.asset.call_count,1)
        for _ in range(2):
            pub.verify_assets(api,{"fixture":meta},value,public=True)
        self.assertEqual(http.public_asset.call_count,2)
        changed={**meta,"updated_at":"changed"}
        pub.verify_assets(api,{"fixture":changed},value)
        self.assertEqual(http.asset.call_count,2)
        no_digest={**changed,"digest":None}
        for _ in range(2):
            pub.verify_assets(api,{"fixture":no_digest},value)
        self.assertEqual(http.asset.call_count,4)
        http.asset.return_value=b"corrupt"
        with self.assertRaises(ValueError):
            pub.verify_assets(api,{"fixture":changed},value)
        http.asset.return_value=raw
        pub.verify_assets(api,{"fixture":changed},value)
        self.assertEqual(http.asset.call_count,6)
        # A fresh invocation has no previously verified byte identities.
        pub.verify_assets(Publisher(http,None,None),{"fixture":changed},value)
        self.assertEqual(http.asset.call_count,7)
        http.public_asset.return_value=b"corrupt"
        with self.assertRaises(ValueError):
            pub.verify_assets(api,{"fixture":changed},value,public=True)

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

    def test_real_http_adapter_publication_request_budget(self):
        # Drive the real Publisher and HTTP request builder through the
        # durable fixture. No live effects or real credentials.
        import release_publication_http as http
        from ci_read_metrics import Metrics
        remote=self.api
        transport=http.HTTP("fixture-token",metrics=Metrics())
        observed=[]
        prefix="/repos/"+http.REPO
        def reply(request,timeout):
            url=urllib.parse.urlsplit(request.full_url)
            method=request.get_method()
            auth=request.get_header("Authorization")
            public=auth is None
            visible=remote.release is not None and remote.release["draft"] is False
            self.assertIn(auth,(None,"Bearer fixture-token"))
            if url.hostname=="github.com":
                self.assertTrue(public)
                self.assertTrue(visible)
                path=url.path.split("/")
                self.assertEqual(path[1:5],["vanishs","boxweave","releases","download"])
                self.assertEqual(path[5],self.tag)
                observed.append((visible,True,"public-asset"))
                return io.BytesIO(remote.public_bytes(self.tag,path[6]))
            self.assertIn(url.hostname,("api.github.com","uploads.github.com"))
            self.assertTrue(url.path.startswith(prefix))
            path=url.path[len(prefix):].lstrip("/")
            observed.append((visible,public,path))
            # Any accidental anonymous request before visibility would fail
            # on the same confirmed long-limit condition as the real incident.
            if public and not visible:
                raise urllib.error.HTTPError(request.full_url,403,"fixture quota",
                    {"X-RateLimit-Remaining":"0","Retry-After":"3600"},None)
            if method=="GET":
                if path=="":
                    value={"id":candidate.REPO_ID,"full_name":http.REPO,"permissions":{"push":True}}
                elif path=="branches/v1":
                    value={"name":"v1","protected":True,"commit":{"sha":remote.head}}
                elif path=="releases/latest":
                    value={"id":remote.latest,"draft":False,"prerelease":False}
                elif path=="releases":
                    value=[remote.release] if remote.release is not None else []
                elif path=="releases/tags/"+self.tag or path=="releases/42":
                    value=remote.release
                elif path=="git/matching-refs/tags/"+self.tag:
                    value=[] if remote.tag is None else [
                        {"ref":"refs/tags/"+self.tag,"object":{"type":"commit","sha":remote.tag}}]
                elif path=="git/ref/tags/"+self.tag:
                    self.assertFalse(public)
                    self.assertIsNotNone(remote.tag)
                    value={"ref":"refs/tags/"+self.tag,
                           "object":{"type":"commit","sha":remote.tag}}
                elif path.startswith("releases/assets/"):
                    self.assertFalse(public)
                    return io.BytesIO(remote.asset_bytes(int(path.split("/")[-1])))
                else:
                    self.fail("unexpected GET "+path)
            elif method=="POST" and path=="git/refs":
                self.assertFalse(public)
                data=json.loads(request.data)
                self.assertEqual(data["ref"],"refs/tags/"+self.tag)
                remote.create_tag(self.tag,data["sha"])
                value={}
            elif method=="POST" and path=="releases":
                self.assertFalse(public)
                data=json.loads(request.data)
                self.assertTrue(data["draft"])
                self.assertEqual(data["make_latest"],"false")
                remote.create_draft(data["tag_name"],data["target_commitish"],data["body"],data["prerelease"])
                value=remote.release
            elif method=="POST" and path=="releases/42/assets":
                self.assertFalse(public)
                self.assertEqual(url.hostname,"uploads.github.com")
                name=urllib.parse.parse_qs(url.query)["name"][0]
                aid=remote.add(name,request.data)
                remote.effect("upload")
                value={"id":aid}
            elif method=="PATCH" and path=="releases/42":
                self.assertFalse(public)
                data=json.loads(request.data)
                self.assertIs(data["draft"],False)
                remote.publish_draft(42,data["make_latest"]=="true")
                value=remote.release
            else:
                self.fail("unexpected effect "+method+" "+path)
            return io.BytesIO(json.dumps(value).encode())
        transport.opener=Mock()
        transport.opener.open.side_effect=reply
        publisher=http.Publisher(transport,self.approval,lambda *_: None)
        self.api=publisher
        def public_git(tag):
            self.assertEqual(tag,self.tag)
            self.assertFalse(remote.release["draft"])
            observed.append((True,True,"public-git-tag"))
            return remote.public_tag(tag)
        with patch.object(http,"public_git_tag",side_effect=public_git):
            self.begin()
            for _ in range(15):
                if self.row["state"]=="PUBLISHED":
                    break
                publisher.bind(self.row["publication"],self.row.get("release_id"))
                self.step()
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(remote.calls,["tag","draft",*["upload"]*7,"publish"])
        before=[x for x in observed if not x[0]]
        self.assertFalse(any(x[1] for x in before))
        pre_latest=sum(x[2]=="releases/latest" for x in before)
        public_metadata=[x[2] for x in observed if x[1] and x[2] not in ("public-asset","public-git-tag")]
        self.assertEqual(public_metadata.count("releases/latest"),1)
        self.assertEqual(public_metadata.count("releases/tags/"+self.tag),1)
        self.assertEqual(public_metadata.count("git/matching-refs/tags/"+self.tag),0)
        self.assertEqual(sum(x[2]=="public-git-tag" for x in observed),1)
        self.assertEqual(sum(x[2]=="public-asset" for x in observed),7)
        self.assertEqual(pre_latest,22)
        self.assertEqual(len(public_metadata),2)
        bound_reads=sum(x[2]=="git/ref/tags/"+self.tag for x in before)
        prefix_reads=sum(x[2]=="git/matching-refs/tags/"+self.tag for x in before)
        # The actual bound draft route uses one exact ref per fresh draft
        # guard, not a pair of prefix scans. Pre-admission keeps absence proof.
        self.assertEqual(bound_reads,26)
        self.assertEqual(prefix_reads,7)
        print(f"RELEASE_AUTH_TAG_FIXTURE: bound_exact={bound_reads} prebind_prefix={prefix_reads}")
        # Independent public proof: Release and Latest REST, one exact
        # credential-free Git tag read, plus all public asset downloads.
        print("RELEASE_AUTH_READ_FIXTURE: pre_latest_auth=22 pre_anonymous=0 post_anonymous_metadata=2 public_git_tag=1 public_assets=7")

    def test_known_id_read_does_not_fall_back_to_release_listing(self):
        self.begin()
        self.until("UPLOAD_PENDING")
        with patch.object(self.api,"find_release",side_effect=AssertionError("bound ID must not list")):
            self.step()
            self.until("VISIBILITY_PENDING")
            self.until("PUBLISHED")
        self.assertEqual(self.api.calls.count("publish"),1)

    def test_public_digest_reuse_preserves_independent_final_checks(self):
        self.begin()
        self.until("VISIBILITY_PENDING")
        for asset in self.api.release["assets"]:
            asset["digest"]="sha256:"+self.row["publication"]["files"][asset["name"]]["sha256"]
        self.api.publish_draft(self.row["release_id"],False)
        with patch.object(self.api,"asset_bytes",side_effect=AssertionError("duplicate auth download")), \
                patch.object(self.api,"public_tag",return_value="e"*40):
            with self.assertRaisesRegex(ValueError,"public tag/source mismatch"):
                pub.reconcile(self.store,self.api,self.row)
        self.assertEqual(self.store.get(self.row["intent_id"])["state"],"PUBLISHING")
        with patch.object(self.api,"asset_bytes",side_effect=AssertionError("duplicate auth download")):
            self.row=pub.reconcile(self.store,self.api,self.row)
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls.count("publish"),1)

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
        self.assertEqual(self.api.calls,["tag","draft",*["upload"]*7,"publish"])
        self.api.head="c"*40
        self.api.latest=99
        self.api.allowed=False
        self.assertEqual(pub.reconcile(self.store,self.api,self.row),self.row)
        self.assertEqual(len(self.api.calls),10)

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
        self.assertEqual(self.api.calls,["tag","draft",*["upload"]*7,"publish"])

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
        by_id=self.api.release_by_id
        def lagged_visibility(rid):
            nonlocal stale
            if not self.api.release["draft"] and stale:
                stale-=1
                return before
            return by_id(rid)
        public=self.api.public_release
        misses=2
        def lagged_public(tag):
            nonlocal misses
            if misses:
                misses-=1
                return None
            return public(tag)
        with patch.object(self.api,"release_by_id",side_effect=lagged_visibility),patch.object(self.api,"public_release",side_effect=lagged_public),patch.object(pub.time,"sleep") as sleep:
            self.step()
            self.assertEqual(sleep.call_count,4)
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls,["tag","draft",*["upload"]*7,"publish"])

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
        for name in ("release.json","SHA256SUMS","install.sh","uninstall.sh","LICENSES.txt"):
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
