"""Metadata closeout fault-injection tests; no live GitHub writes."""
import copy
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

import release_closeout as c
import release_closeout_github as g
import release_intent as i
import release_version_plan as p
import release_publication as pub
import test_release_publication as fixture
from release_intent_remote_store import RemoteStore

A,B,C,D="a"*40,"b"*40,"c"*40,"d"*40


class API:
    def __init__(self,row):
        self.head=row["merged_source"]
        self.latest=row["publication_receipt"]["release_id"]
        self.files={c.SELECTOR:"UNPUBLISHED\n",c.CURRENT:None}
        self.branches={}
        self.prs={}
        self.commits={}
        self.calls=[]
        self.lost=None
        self.public_stale=False
        self.quality="success"

    def effect(self,name):
        self.calls.append(name)
        if self.lost==name:
            self.lost=None
            raise ConnectionError("lost response")

    def verify_publication(self,row):
        assert row["state"]=="PUBLISHED"

    def latest_id(self): return self.latest
    def protected_head(self): return self.head
    def is_ancestor(self,base,head): return True
    def read_files(self,sha): return copy.deepcopy(self.files)
    def public_files(self):
        return {} if self.public_stale else copy.deepcopy(self.files)
    def read_branch(self,branch): return self.branches.get(branch)
    def read_pr(self,branch): return copy.deepcopy(self.prs.get(branch))
    def create_branch(self,spec):
        sha=str(len(self.branches)+1)*40
        self.branches[spec["branch"]]=sha
        self.commits[sha]=(spec["base"],spec["files"],None)
        self.effect("branch")
    def verify_commit(self,base,sha,files,branch=None):
        return self.commits.get(sha)==(base,files,branch)
    def create_pr(self,spec):
        self.prs[spec["branch"]]={"number":len(self.prs)+1,"head_sha":spec["branch_sha"],
                                  "head_ref":spec["branch"],"base_ref":"v1","intent_id":spec["key"],
                                  "repository":"vanishs/boxweave",
                                  "base_sha":spec["base"],"state":"open","merged":False,
                                  "mergeable":True,"merge_state":"clean"}
        self.effect("pr")
    def check_runs(self,head):
        return [{"id":1,"head_sha":head,"name":"quality-gate","app":{"id":15368},
                 "status":"completed","conclusion":self.quality}]
    def merge_pr(self,number,expected_head):
        pr=next(x for x in self.prs.values() if x["number"]==number)
        assert pr["head_sha"]==expected_head and pr["base_sha"]==self.head
        base,files,_=self.commits[expected_head]
        self.commits[D]=(base,files,expected_head)
        self.head=D
        self.files=copy.deepcopy(files)
        pr.update(state="closed",merged=True,merge_commit_sha=D)
        self.effect("merge")


class CloseoutTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.PublicationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def published(self,stable=True):
        f=self.f
        if stable:
            # Reuse the stable-channel publication fixture, including exact
            # six asset verification and recovered visibility receipt.
            f.test_stable_latest_policy()
        else:
            f.begin()
            f.until("PUBLISHED")
        self.row=f.row
        self.store=f.store
        self.api=API(self.row)

    def begin(self): self.row=c.begin(self.store,self.api,self.row)
    def step(self): self.row=c.advance(self.store,self.api,self.row)
    def reload(self):
        self.store=RemoteStore(self.store.http)
        self.row=self.store.get(self.row["intent_id"])

    def test_recorded_closeout_uses_zero_anonymous_reads_or_asset_downloads(self):
        self.published()
        remote=self.f.api
        for asset in remote.release["assets"]:
            asset["digest"]="sha256:"+self.row["publication_receipt"]["assets"][asset["name"]]["sha256"]
        reader=Mock(wraps=remote)
        reader.public_release.side_effect=AssertionError("anonymous quota exhausted")
        reader.public_tag.side_effect=AssertionError("anonymous quota exhausted")
        reader.public_bytes.side_effect=AssertionError("anonymous quota exhausted")
        reader.latest_id.side_effect=AssertionError("anonymous quota exhausted")
        adapter=g.CloseoutAPI(Mock(),reader)
        for _ in range(10):
            adapter.verify_publication(self.row)
            self.assertEqual(adapter.latest_id(),remote.latest)
        self.assertEqual(reader.release_by_id.call_count,10)
        self.assertEqual(reader.recorded_tag.call_count,10)
        reader.asset_bytes.assert_not_called()
        reader.latest_id.assert_not_called()
        reader.public_release.assert_not_called()
        # Missing server digest requires actual authenticated bytes; drift
        # must fail even after a prior successful invocation-local check.
        asset=remote.release["assets"][0]
        asset.pop("digest")
        adapter.verify_publication(self.row)
        reader.asset_bytes.assert_called_once_with(asset["id"])
        asset["id"]+=1000
        with self.assertRaisesRegex(ValueError,"recorded publication asset changed"):
            adapter.verify_publication(self.row)
        print("CLOSEOUT_RECEIPT_FIXTURE observations=10 anonymous_rest=0 public_asset=0 authenticated_asset=0")

    def test_recorded_receipt_rejects_wrong_source_and_latest_drift(self):
        self.published()
        remote=self.f.api
        adapter=g.CloseoutAPI(Mock(),remote)
        adapter.verify_publication(self.row)
        remote.tag=C
        with self.assertRaisesRegex(ValueError,"tag/source mismatch"):
            adapter.verify_publication(self.row)
        remote.tag=self.row["merged_source"]
        remote.release["draft"]=True
        with self.assertRaises(ValueError):
            adapter.verify_publication(self.row)
        remote.release["draft"]=False
        remote.latest=99
        self.assertEqual(adapter.latest_id(),99)

    def test_stable_exact_metadata_and_no_republish(self):
        self.published()
        self.begin()
        self.assertTrue(c.pending(self.row))
        self.assertEqual(set(self.row["closeout"]["files"]),{c.SELECTOR,c.CURRENT})
        for _ in range(4): self.step()
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.assertEqual(self.api.calls,["branch","pr","merge"])
        self.assertEqual(self.api.files[c.SELECTOR],self.row["publication"]["tag"]+"\n")
        self.assertIn("Publication and selector promotion do not certify any installed host",self.api.files[c.CURRENT])

    def test_rc_does_not_read_or_write_selector(self):
        self.published(False)
        self.api.read_files=Mock(side_effect=AssertionError("RC selector read"))
        self.begin()
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.row["closeout"]["scope"],"RC_NO_STABLE_MUTATION")
        self.assertEqual(self.api.calls,[])

    def test_lost_branch_pr_merge_responses(self):
        self.published()
        self.begin()
        for effect in ("branch","pr","merge"):
            self.api.lost=effect
            with self.assertRaises(ConnectionError):
                self.step()
            self.reload()
            self.step()
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.api.calls,["branch","pr","merge"])

    def test_public_readback_delayed_and_head_advanced_after_merge(self):
        self.published()
        self.begin()
        self.step()
        self.step()
        self.api.public_stale=True
        with self.assertRaisesRegex(ValueError,"public readback mismatch"):
            self.step()
        self.api.head=C
        self.assertEqual(self.row["state"],"PUBLISHED")
        self.api.public_stale=False
        self.reload()
        self.step()
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.api.calls.count("merge"),1)

    def test_delayed_metadata_effect_reads_are_bounded_and_never_replayed(self):
        self.published()
        self.begin()
        original_branch = self.api.read_branch
        def branch_read(branch):
            if "branch" in self.api.calls and branch_read.first:
                branch_read.first = False
                return None
            return original_branch(branch)
        branch_read.first = True
        with patch.object(self.api,"read_branch",side_effect=branch_read),patch.object(pub.time,"sleep") as sleep:
            self.step()
            sleep.assert_called_once_with(1)
        original_pr = self.api.read_pr
        def pr_read(branch):
            if "pr" in self.api.calls and pr_read.first:
                pr_read.first = False
                return None
            return original_pr(branch)
        pr_read.first = True
        with patch.object(self.api,"read_pr",side_effect=pr_read),patch.object(pub.time,"sleep") as sleep:
            self.step()
            sleep.assert_called_once_with(1)
        before = copy.deepcopy(self.row["closeout"]["before"])
        files = self.row["closeout"]["files"]
        with patch.object(self.api,"public_files",side_effect=[before,files]),patch.object(pub.time,"sleep") as sleep:
            self.step()
            sleep.assert_called_once_with(1)
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.api.calls,["branch","pr","merge"])

    def test_metadata_merge_readback_timeout_never_repeats_in_invocation(self):
        self.published()
        self.begin()
        self.step()
        self.step()
        original_read = self.api.read_pr
        stale = original_read(self.row["closeout"]["branch"])
        def read(branch):
            return copy.deepcopy(stale) if "merge" in self.api.calls else original_read(branch)
        with patch.object(self.api,"read_pr",side_effect=read),patch.object(pub.time,"sleep") as sleep:
            with self.assertRaisesRegex(pub.ObservationPending,"metadata merge PR readback pending"):
                self.step()
            self.assertEqual(sleep.call_count,4)
        self.assertEqual(self.row["closeout"]["stage"],"MERGE_PENDING")
        self.assertEqual(self.api.calls,["branch","pr","merge"])
        self.reload()
        self.step()
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.api.calls,["branch","pr","merge"])

    def test_metadata_pr_timeout_preserves_original(self):
        self.published()
        self.begin()
        self.step()
        with patch.object(self.api,"read_pr",return_value=None),patch.object(pub.time,"sleep") as sleep:
            with self.assertRaisesRegex(pub.ObservationPending,"metadata PR readback pending"):
                self.step()
            self.assertEqual(sleep.call_count,4)
        self.assertEqual(self.row["closeout"]["stage"],"PR_PENDING")
        self.reload()
        self.step()
        self.assertEqual(self.api.calls,["branch","pr"])

    def test_stale_base_requires_closed_original_then_new_round(self):
        self.published()
        self.begin()
        self.step()
        self.step()
        self.api.head=C
        with self.assertRaisesRegex(ValueError,"protected head advanced"):
            self.step()
        branch=self.row["closeout"]["branch"]
        self.api.prs[branch]["state"]="closed"
        self.step()
        self.assertEqual(self.row["closeout"]["generation"],2)
        self.assertNotEqual(self.row["closeout"]["branch"],branch)
        for _ in range(4): self.step()
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.api.calls,["branch","pr","branch","pr","merge"])

    def test_drift_before_pr_replans_without_force(self):
        self.published()
        self.begin()
        self.step()
        self.api.head=C
        self.step()
        self.assertEqual(self.row["closeout"]["generation"],2)
        for _ in range(4): self.step()
        self.assertFalse(c.pending(self.row))
        self.assertEqual(self.api.calls,["branch","branch","pr","merge"])

    def test_no_downgrade_or_prerelease_or_latest_drift(self):
        self.published()
        for old in ("v1.999.0\n","v1.0.0-rc.1\n","invalid"):
            self.api.files[c.SELECTOR]=old
            with self.assertRaises(ValueError): self.begin()
        self.api.files[c.SELECTOR]="UNPUBLISHED\n"
        self.api.latest=999
        with self.assertRaisesRegex(ValueError,"not current Latest"): self.begin()
        self.assertEqual(self.api.calls,[])

    def test_failed_gate_or_foreign_commit_never_merge(self):
        self.published()
        self.begin()
        self.step()
        self.step()
        self.api.quality="failure"
        with self.assertRaisesRegex(ValueError,"quality gate failed"): self.step()
        self.api.quality="success"
        self.api.commits[self.row["closeout"]["branch_sha"]]=(A,{},None)
        with self.assertRaisesRegex(ValueError,"metadata PR changed"): self.step()
        self.assertNotIn("merge",self.api.calls)


class AdapterTests(unittest.TestCase):
    def test_exact_two_file_tree_and_parents(self):
        api=g.CloseoutAPI(Mock(),Mock())
        api.commit=Mock(side_effect=lambda sha:{"tree":{"sha":sha},"parents":[{"sha":A}] if sha==B else [{"sha":A},{"sha":B}]})
        old={"VERSION":("100644","blob",A),c.SELECTOR:("100644","blob",A)}
        new={**old,c.SELECTOR:("100644","blob",B),c.CURRENT:("100644","blob",C)}
        api.tree=Mock(side_effect=lambda sha:copy.deepcopy(old if sha==A else new))
        files={c.SELECTOR:"v1.0.0\n",c.CURRENT:"record\n"}
        import base64
        def blob(path):
            digest=path.rsplit("/",1)[1]
            raw={B:files[c.SELECTOR],C:files[c.CURRENT]}[digest].encode()
            return {"sha":digest,"encoding":"base64","size":len(raw),
                    "content":base64.b64encode(raw).decode()}
        api.http.get.side_effect=blob
        self.assertTrue(api.verify_commit(A,B,files))
        self.assertEqual(api.commit.call_count,2)
        self.assertEqual(api.tree.call_count,2)
        self.assertEqual(api.http.get.call_count,2)
        self.assertTrue(api.verify_commit(A,D,files,B))
        self.assertEqual(api.http.get.call_count,2)
        returned=api.read_files(B)
        returned[c.SELECTOR]="tampered caller copy"
        self.assertEqual(api.read_files(B),files)
        self.assertEqual(api.http.get.call_count,2)
        self.assertFalse(api.verify_commit(A,D,files,C))
        new["VERSION"]=("100644","blob",B)
        self.assertFalse(api.verify_commit(A,B,files))

    def test_metadata_blob_cache_revalidates_new_identity_and_invalid_entry(self):
        import base64
        api=g.CloseoutAPI(Mock(),Mock())
        entries={c.SELECTOR:("100644","blob",A)}
        def blob(path):
            digest=path.rsplit("/",1)[1]
            raw=b"v1.0.0\n" if digest==A else b"v1.0.1\n"
            return {"sha":digest,"encoding":"base64","size":len(raw),
                    "content":base64.b64encode(raw).decode()}
        api.http.get.side_effect=blob
        self.assertEqual(api._read_metadata_entries(entries)[c.SELECTOR],"v1.0.0\n")
        self.assertEqual(api._read_metadata_entries(entries)[c.SELECTOR],"v1.0.0\n")
        self.assertEqual(api.http.get.call_count,1)
        entries[c.SELECTOR]=("100644","blob",B)
        self.assertEqual(api._read_metadata_entries(entries)[c.SELECTOR],"v1.0.1\n")
        self.assertEqual(api.http.get.call_count,2)
        entries[c.SELECTOR]=("120000","blob",B)
        with self.assertRaisesRegex(ValueError,"not a regular file"):
            api._read_metadata_entries(entries)
        entries[c.SELECTOR]=("100644","blob",C)
        api.http.get.side_effect=None
        api.http.get.return_value={"sha":C,"encoding":"base64","size":9,"content":"eA=="}
        with self.assertRaisesRegex(ValueError,"size mismatch"):
            api._read_metadata_entries(entries)
        self.assertNotIn(C,api._metadata_blobs)

    def test_ancestor_requires_exact_compare_base(self):
        api=g.CloseoutAPI(Mock(),Mock())
        api.http.get.return_value={"status":"ahead","merge_base_commit":{"sha":A},"base_commit":{"sha":A}}
        self.assertTrue(api.is_ancestor(A,B))
        api.http.get.return_value["merge_base_commit"]["sha"]=C
        self.assertFalse(api.is_ancestor(A,B))


if __name__=="__main__":
    unittest.main()
