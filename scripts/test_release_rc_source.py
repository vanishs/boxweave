"""Real temporary Git ancestry plus mocked read-only repository observations."""
import copy
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import release_rc_source as r
from release_repository import PRODUCTION


class SourceSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root/"VERSION").write_text("1.0.0\n")
        self.git("add", "VERSION")
        self.anchor = self.commit("v1 foundation")
        self.git("checkout", "-qb", "feat/test")
        self.branch = self.commit("topic")
        self.git("checkout", "--detach", self.anchor)
        self.controller = self.commit("protected v1")
        self.repo = {"id": PRODUCTION.id, "full_name": PRODUCTION.name}
        self.pr = {"number": 42, "state": "open", "draft": True,
                   "head": {"repo": self.repo, "ref": "feat/test", "sha": self.branch},
                   "base": {"repo": self.repo, "ref": "v1", "sha": self.controller}}
        self.rows = {"": self.repo, "branches/v1": {"name": "v1", "protected": True,
                                                   "commit": {"sha": self.controller}},
                     "branches/feat%2Ftest": {"name": "feat/test", "commit": {"sha": self.branch}},
                     "pulls/42": self.pr}
        self.api = Mock()
        self.api.request.side_effect = self.request
        self.api.require_protected_head.side_effect = self.protected

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.DEVNULL, text=True).strip()

    def commit(self, message):
        (self.root/"README.md").write_text(message+"\n")
        self.git("add", "README.md")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def request(self, path):
        return copy.deepcopy(self.rows[path])

    def protected(self, source):
        row = self.rows["branches/v1"]
        if not row["protected"] or row["commit"]["sha"] != source:
            raise ValueError("protected source moved")

    def resolve(self, **kwargs):
        return r.resolve(self.api, self.root, self.controller, self.anchor, **kwargs)

    def test_default_and_explicit_branch_and_draft_pr(self):
        default = self.resolve()
        self.assertEqual(default["kind"], "protected-v1")
        self.assertEqual(default["source"], self.controller)
        branch = self.resolve(branch="feat/test", expected_source=self.branch)
        self.assertEqual(branch["kind"], "branch")
        self.assertEqual(branch["source"], self.branch)
        self.assertEqual(branch["controller_source"], self.controller)
        self.assertIsNone(branch["pr"])
        pr = self.resolve(pr=42)
        self.assertEqual(pr["source"], self.branch)
        self.assertEqual(pr["pr"], {"number": 42, "base_source": self.controller})

    def test_numeric_and_hash_dispatch_select_same_exact_pr(self):
        with patch.object(r,"V1_LINEAGE_ANCHOR",self.anchor):
            a=r.select_dispatch_origin(self.api,self.root,self.controller,"42")
            b=r.select_dispatch_origin(self.api,self.root,self.controller,"#42",self.branch)
            self.assertEqual(a,b)
            self.assertEqual(a["source"],self.branch)
            self.assertEqual(a["pr"]["number"],42)
            for invalid in ("0","#0","042","#042","12345678901"):
                with self.subTest(invalid=invalid),self.assertRaisesRegex(ValueError,"invalid RC PR number"):
                    r.select_dispatch_origin(self.api,self.root,self.controller,invalid)
            with self.assertRaisesRegex(ValueError,"requested RC source changed"):
                r.select_dispatch_origin(self.api,self.root,self.controller,"42",self.controller)

    def test_baseline_fetch_retains_full_git_ancestry(self):
        import hashlib
        import release_plan as planner
        from test_release_version_plan import release
        # The Stable tag must be an intermediate ancestor, not the anchor
        # itself. A depth=1 fetch of this already present tag severs lineage.
        self.git("checkout","--detach",self.anchor)
        stable=self.commit("released baseline")
        self.git("tag","v1.0.0",stable)
        controller=self.commit("new protected controller")
        self.git("checkout","-qb","feat/baseline-proof")
        topic=self.commit("RC candidate")
        with tempfile.TemporaryDirectory() as tmp:
            checkout=Path(tmp)/"checkout"
            subprocess.run(["git","clone","--quiet","--no-tags",self.root.as_uri(),str(checkout)],
                           check=True,timeout=30)
            subprocess.run(["git","-C",str(checkout),"checkout","--quiet","--detach",controller],
                           check=True,timeout=30)
            origin={"format":1,"kind":"branch","repository":PRODUCTION.plan_identity(),
                    "ref":"refs/heads/feat/baseline-proof","source":topic,
                    "controller_source":controller,"lineage_anchor":self.anchor,
                    "pr":{"number":42,"base_source":controller}}
            r.verify_pinned_objects(checkout,origin)
            raw=r.policy.json_bytes({"format":1,"product":"boxweave-v1","tag":"v1.0.0",
                                      "version":"1.0.0","source":stable})
            record=release(source=stable)
            record["manifest_sha256"]=hashlib.sha256(raw).hexdigest()
            api=Mock()
            api.manifest.return_value=raw
            with patch.object(planner,"REMOTE",self.root.as_uri()):
                planner.verify_baseline(checkout,api,record)
            self.assertEqual(planner.run_git(checkout,"rev-parse","--is-shallow-repository"),"false")
            self.assertEqual(r.verify_pinned_objects(checkout,origin),origin)
            self.assertEqual(planner.run_git(checkout,"rev-parse","HEAD"),controller)
            self.assertEqual(planner.run_git(checkout,"rev-parse","refs/tags/v1.0.0"),stable)
            api.manifest.assert_called_once_with("v1.0.0")

    def test_resume_pin_does_not_follow_moved_or_deleted_branch(self):
        origin = self.resolve(pr=42)
        self.rows["branches/feat%2Ftest"]["commit"]["sha"] = self.controller
        self.rows.pop("pulls/42")
        self.api.reset_mock()
        self.assertEqual(r.verify_pinned_objects(self.root, origin), origin)
        self.api.request.assert_not_called()
        del self.rows["branches/feat%2Ftest"]
        self.assertEqual(r.verify_pinned_objects(self.root, origin), origin)
        with self.assertRaises(ValueError):
            r.verify_pinned_objects(self.root, {**origin, "source": "f"*40})

    def test_wrong_repository_or_pr_or_selector(self):
        for kwargs in ({"branch": "main"}, {"branch": "refs/heads/v1"}, {"branch": "release/v1.0.1-rc.1"},
                       {"branch": "release-intent-journal"}, {"branch": "foo/../bar"}, {"branch": "-x"},
                       {"branch": "feat/test", "pr": 42}, {"pr": True},
                       {"branch": "feat/test", "expected_source": self.controller}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.resolve(**kwargs)
        for field, value in (("state", "closed"), ("number", 43),
                             ("head", {**self.pr["head"], "repo": {"id": 99, "full_name": "fork/boxweave"}}),
                             ("base", {**self.pr["base"], "ref": "main"}),
                             ("head", {**self.pr["head"], "sha": self.controller})):
            old = self.pr[field]
            self.pr[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.resolve(pr=42)
            self.pr[field] = old

    def test_real_git_preparation_and_retained_origin(self):
        import release_prepare as prepare
        from release_intent_github import GithubIntentAPI
        from release_intent_remote_store import RemoteStore
        from test_release_intent_remote_store import GitFixture
        from test_release_version_plan import snapshot, release
        origin=self.resolve(pr=42)
        inventory=Mock()
        git_api=GitHubFixture(self)
        adapter=GithubIntentAPI(git_api,rc_root=self.root,rc_lineage_anchor=self.anchor)
        journal={"format":1,"intents":{}}
        comparison=r.policy.compare_catalogs(snapshot(self.anchor),snapshot(self.branch))
        proposed=r.policy.propose([release(source=self.anchor)],[],"1.0.0","rc",
                                 {"kind":"patch","reason":"fixture"},comparison,rc_origin=origin)
        proposed["inventory_scope"]="authenticated"
        # Source capture is read-only; protected preparation recomputes its
        # plan with retained capture bytes, never compiles the topic branch.
        def capture_plan(root,source,api,reservations,channel,reviews,**kwargs):
            self.assertEqual(source,self.branch)
            self.assertEqual(kwargs["rc_origin"],origin)
            self.assertTrue(kwargs["public_audit"])
            kwargs["capture_record"].update({self.branch:snapshot(self.branch),self.anchor:snapshot(self.anchor)})
            return {"status":"audit_only","advisory_status":"proposed"}
        with patch.object(prepare.planner,"plan",side_effect=capture_plan):
            bundle=prepare.capture_bundle(self.root,self.controller,1,"rc",rc_origin=origin,journal=journal)
        self.assertEqual(bundle["source"],self.controller)
        self.assertEqual(bundle["rc_origin"],origin)
        def trusted_plan(root,source,api,reservations,channel,reviews,**kwargs):
            self.assertEqual(source,self.branch)
            self.assertEqual(kwargs["rc_origin"],origin)
            self.assertEqual(kwargs["capture_source"](root,self.branch),snapshot(self.branch))
            return proposed
        store=RemoteStore(GitFixture())
        with patch.object(prepare.planner,"plan",side_effect=trusted_plan):
            with self.assertRaisesRegex(ValueError,"capture RC origin mismatch"):
                prepare.plan_from_bundle(self.root,self.controller,1,"rc",bundle,inventory,[])
            ready=prepare.prepare(self.root,self.controller,1,"fixture","rc",store,adapter,
                                  inventory,bundle,rc_origin=origin,journal_aware=True)
        self.assertEqual(ready["state"],"SOURCE_READY")
        self.assertEqual(ready["prepared_source"],self.branch)
        original=store.get(ready["intent_id"])
        self.assertNotIn("pr_number",original)
        self.assertEqual(original["plan"]["rc_origin"],origin)
        self.rows.pop("branches/feat%2Ftest")
        self.rows.pop("pulls/42")
        resumed=prepare.prepare(self.root,self.controller,2,"fixture","rc",store,adapter,
                                inventory,resume_id=ready["intent_id"])
        self.assertEqual(resumed,ready)
        with self.assertRaisesRegex(ValueError,"cannot replace"):
            prepare.prepare(self.root,self.controller,3,"fixture","rc",store,adapter,
                            inventory,resume_id=ready["intent_id"],rc_origin=origin,journal_aware=True)
        with self.assertRaisesRegex(ValueError,"lineage differs"):
            GithubIntentAPI(git_api,rc_root=self.root,rc_lineage_anchor=self.controller).verify_rc_preparation(proposed)
        with self.assertRaisesRegex(ValueError,"adapter not enabled"):
            GithubIntentAPI(git_api).verify_rc_preparation(proposed)

    def test_branch_change_during_selection(self):
        calls = 0
        def changed(path):
            nonlocal calls
            if path == "branches/feat%2Ftest":
                calls += 1
                if calls == 2:
                    return {"name": "feat/test", "commit": {"sha": self.controller}}
            return self.request(path)
        self.api.request.side_effect = changed
        with self.assertRaisesRegex(ValueError, "changed during selection"):
            self.resolve(branch="feat/test")

    def test_unrelated_history_and_protected_controller_change(self):
        self.git("checkout", "--orphan", "legacy")
        self.git("rm", "-rf", ".")
        foreign = self.commit("legacy")
        self.git("checkout", "--detach", self.controller)
        self.rows["branches/feat%2Ftest"]["commit"]["sha"] = foreign
        with self.assertRaisesRegex(ValueError, "outside verified v1 lineage"):
            self.resolve(branch="feat/test")
        self.rows["branches/v1"]["commit"]["sha"] = self.branch
        with self.assertRaises(ValueError):
            self.resolve()


class GitHubFixture:
    """Read-only exact local Git-object transport; no ref or release effects."""
    def __init__(self,case):
        self.case=case

    def get(self,path):
        import base64
        if path=="branches/v1":
            return copy.deepcopy(self.case.rows[path])
        if path.startswith("git/commits/"):
            sha=path.rsplit("/",1)[1]
            return {"sha":sha,"tree":{"sha":self.case.git("rev-parse",sha+"^{tree}")}}
        if path.startswith("git/trees/"):
            sha=path.rsplit("/",1)[1]
            entries=[]
            for line in self.case.git("ls-tree",sha).splitlines():
                mode,kind,blob,name=line.split()
                entries.append({"path":name,"mode":mode,"type":kind,"sha":blob})
            return {"sha":sha,"truncated":False,"tree":entries}
        if path.startswith("git/blobs/"):
            sha=path.rsplit("/",1)[1]
            data=subprocess.check_output(["git","-C",str(self.case.root),"cat-file","blob",sha])
            return {"sha":sha,"encoding":"base64","size":len(data),"content":base64.b64encode(data).decode()}
        raise AssertionError(path)


class SequenceTests(unittest.TestCase):
    def test_shared_core_sequence_includes_unpublished_occupancy(self):
        self.assertEqual(r.next_rc_tag("v1.3.0", []), "v1.3.0-rc.1")
        self.assertEqual(r.next_rc_tag("v1.3.0", ["v1.2.0", "v1.3.0-rc.1",
                                                "v1.3.0-rc.8", "v1.4.0-rc.9"]), "v1.3.0-rc.9")
        for core, occupied in (("v1.3.0", ["v1.3.0"]), ("v1.3.0-rc.1", []),
                               ("v1.3.0", ["invalid"]), ("v1.3.0", "invalid")):
            with self.assertRaises(ValueError):
                r.next_rc_tag(core, occupied)


class PlanningAndIntentTests(unittest.TestCase):
    def setUp(self):
        from test_release_version_plan import A, B, C, snapshot, release
        self.A, self.B, self.C = A, B, C
        self.stable = release()
        self.comparison = r.policy.compare_catalogs(snapshot(A), snapshot(B))
        self.origin = {"format":1,"kind":"branch","repository":PRODUCTION.plan_identity(),
                       "ref":"refs/heads/feat/test","source":B,"controller_source":C,
                       "lineage_anchor":A,"pr":None}

    def propose(self, kind="patch", version="1.0.0", occupied=(), releases=None, branch_tags=(), origin=None):
        return r.policy.propose(releases or [self.stable],list(occupied),version,"rc",
                                {"kind":kind,"reason":"fixture"},self.comparison,
                                rc_origin=origin or self.origin,branch_tags=branch_tags)

    def test_no_version_pr_and_shared_suffix(self):
        plan=self.propose(occupied=["v1.0.1-rc.1","v1.0.1-rc.7"])
        self.assertEqual(plan["tag"],"v1.0.1-rc.8")
        self.assertFalse(plan["version_change"])
        self.assertNotIn("version_pr",plan)
        self.assertEqual(plan["source_version"],"1.0.0")
        self.assertEqual(plan["version"],"1.0.1")
        self.assertEqual(self.propose("none")["status"],"proposed")
        self.assertEqual(self.propose("minor")["tag"],"v1.1.0-rc.1")
        self.assertEqual(self.propose("review")["status"],"review")
        self.assertEqual(self.propose(version="1.8.0")["status"],"review")

    def test_experimental_rc_cannot_become_protected_baseline(self):
        from test_release_version_plan import release
        line=release("v1.0.1-rc.2",self.C,2)
        branch=release("v1.1.0-rc.8",self.B,3)
        records=[self.stable,line,branch]
        tags={branch["tag"]}
        self.assertEqual(r.policy.select_baselines(records,branch_tags=tags),(self.stable,line))
        plan=self.propose("minor",releases=records,branch_tags=tags)
        self.assertIsNone(plan["rc_baseline"])
        self.assertEqual(plan["tag"],"v1.1.0-rc.9")
        stable=r.policy.propose(records,[],"1.0.0","stable",{"kind":"patch","reason":"fixture"},
            self.comparison,{"baseline_source":self.C,"candidate_source":self.B,"kind":"patch"},branch_tags=tags)
        self.assertEqual(stable["tag"],"v1.0.1")
        self.assertTrue(stable["version_change"])
        with self.assertRaises(ValueError):
            r.policy.select_baselines(records,branch_tags={self.stable["tag"]})

    def test_intent_pins_branch_without_mutating_version(self):
        import release_intent as intent
        from test_release_intent import Store,Api
        plan={**self.propose(),"inventory_scope":"authenticated"}
        store,api=Store(),Api()
        row=intent.admit(store,plan,run_id=11,actor="fixture")
        with self.assertRaisesRegex(ValueError,"adapter not enabled"):
            intent.advance(store,api,row)
        api.verify_rc_preparation=Mock()
        api.read_version=Mock(return_value="1.0.0")
        ready=intent.advance(store,api,row)
        self.assertEqual(ready["state"],"SOURCE_READY")
        self.assertEqual(ready["merged_source"],self.B)
        self.assertEqual(intent.validate_intent(ready),ready)
        self.assertEqual(api.calls,[])
        api.verify_rc_preparation.assert_called_once_with(plan)
        for change in ({"channel":"stable"},{"candidate_source":self.C},
                       {"version_change":True},{"version_mode":"legacy"}):
            with self.assertRaises(ValueError):
                intent.new_intent({**plan,**change},run_id=12,actor="fixture")
        with self.assertRaises(ValueError):
            intent.apply_event(row,"BRANCH_PENDING",{})
        import release_publication
        with self.assertRaisesRegex(ValueError,"own distribution evidence"):
            release_publication.checked_report(ready,{})

    def test_experimental_publication_requires_distribution_authorization(self):
        import release_intent as intent
        plan={**self.propose(),"inventory_scope":"authenticated"}
        row=intent.new_intent(plan,run_id=11,actor="fixture")
        row=intent.apply_event(row,"SOURCE_READY",{"merged_source":self.B})
        value={"intent_id":row["intent_id"],"source":self.B,"tag":plan["tag"],"manifest_sha256":"1"*64}
        with self.assertRaisesRegex(ValueError,"distribution-only authorization missing"):
            intent.apply_event(row,"PUBLISHING",{"publication":value,
                "publication_sha256":intent.digest(value),"publication_stage":"TAG_PENDING"})

if __name__ == "__main__":
    unittest.main()
