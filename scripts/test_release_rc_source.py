"""Real temporary Git ancestry plus mocked read-only repository observations."""
import copy
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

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

    def test_published_experimental_receipt_must_match_inventory(self):
        import release_intent as intent
        from test_release_version_plan import release
        plan={**self.propose(),"inventory_scope":"authenticated"}
        row=intent.new_intent(plan,run_id=11,actor="fixture")
        row=intent.apply_event(row,"SOURCE_READY",{"merged_source":self.B})
        value={"intent_id":row["intent_id"],"source":self.B,"tag":plan["tag"],"manifest_sha256":"1"*64}
        row=intent.apply_event(row,"PUBLISHING",{"publication":value,
                    "publication_sha256":intent.digest(value),"publication_stage":"TAG_PENDING"})
        row=intent.apply_event(row,"PUBLISHING",{"publication_stage":"DRAFT_PENDING"})
        row=intent.apply_event(row,"PUBLISHING",{"publication_stage":"UPLOAD_PENDING","release_id":8})
        row=intent.apply_event(row,"PUBLISHING",{"publication_stage":"VISIBILITY_PENDING"})
        record=release(plan["tag"],self.B,8)
        records=[self.stable,record]
        def journal(x):
            return {"format":1,"intents":{x["intent_id"]:x}}
        with self.assertRaisesRegex(ValueError,"needs original reconciliation"):
            r.branch_release_tags(journal(row),records)
        receipt={"release_id":8,"tag":plan["tag"],"source":self.B,"release_json_sha256":"1"*64}
        published=intent.apply_event(row,"PUBLISHED",{"publication_stage":"PUBLISHED","publication_receipt":receipt})
        self.assertEqual(r.branch_release_tags(journal(published),records),{plan["tag"]})
        with self.assertRaises(ValueError):
            r.branch_release_tags(journal(published),[self.stable,{**record,"source":self.C}])
        with self.assertRaises(ValueError):
            r.branch_release_tags(journal(published),[self.stable])

if __name__ == "__main__":
    unittest.main()
