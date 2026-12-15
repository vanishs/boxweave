"""P4 controller recovery: real Git trees and original publication journal model."""
import copy
from contextlib import nullcontext
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock,patch

import release_controller_recovery as r
import release_publication as pub
import release_intent as intent
import release_version_plan as policy
import release_publish_prepared as entry
import release_publication_http as http
import test_release_publication as fixture

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.PIPE).decode().strip()

class GitCompatibilityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        git(self.root,"init","-q")
        git(self.root,"config","user.name","Fixture")
        git(self.root,"config","user.email","fixture@example.invalid")
        (self.root/"scripts").mkdir()
        (self.root/"VERSION").write_text("1.0.1\n")
        (self.root/"scripts/release_plan.py").write_text("old\n")
        git(self.root,"add",".");git(self.root,"commit","-qm","source")
        self.source=git(self.root,"rev-parse","HEAD")
        (self.root/"scripts/release_plan.py").write_text("new\n")
        git(self.root,"commit","-qam","controller")
        self.controller=git(self.root,"rev-parse","HEAD")
        self.row={"candidate_build":{"source":self.source}}
        self.api=Mock();self.api.protected_head.return_value=self.controller
        self.env={"GITHUB_SHA":self.controller,"GITHUB_WORKFLOW_SHA":self.controller,"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"2"}
        self.quality={"source":self.controller,"app_id":15368,"check_id":12,"conclusion":"success"}

    def data(self):
        return r.candidate_data(self.root,self.row,self.api,Mock(),self.env)

    def test_real_git_separate_checkout(self):
        with patch("release_artifact_fetch.quality_checks",return_value=[]),patch("release_acceptance.quality_check",return_value=self.quality):
            with self.data() as (data,guard):
                self.assertNotEqual(data,self.root)
                self.assertEqual(git(data,"rev-parse","HEAD"),self.source)
                self.assertEqual((data/"scripts/release_plan.py").read_text(),"old\n")
                self.assertEqual((self.root/"scripts/release_plan.py").read_text(),"new\n")
                self.assertEqual(guard.changes[0]["path"],"scripts/release_plan.py")
                guard.check(self.source)
                self.api.protected_head.return_value=self.source
                with self.assertRaises(ValueError):guard.check(self.source)
            self.assertFalse(data.exists())

    def test_independent_v1_advance_with_pinned_controller(self):
        # Reproduce the actual unrelated triage merge plus future runtime Go work.
        (self.root/".github/workflows").mkdir(parents=True)
        (self.root/".github/workflows/copilot-triage.yml").write_text("name: fixture\n")
        (self.root/"internal/control").mkdir(parents=True)
        (self.root/"internal/control/box.go").write_text("package control\n")
        git(self.root,"add",".");git(self.root,"commit","-qm","independent development")
        live=git(self.root,"rev-parse","HEAD")
        git(self.root,"checkout","-q","--detach",self.controller)
        self.api.protected_head.return_value=live
        r.independent_advance(self.root,self.controller,live)
        self.assertEqual(git(self.root,"rev-parse","HEAD"),self.controller)
        self.assertEqual(r.verify_resume_controller(self.root,self.api,self.env),self.controller)
        p=http.Publisher(Mock(),None,None)
        p.candidate_root=self.root
        p.protected_head=Mock(return_value=live)
        p.require_candidate_source(self.controller)
        with patch("release_artifact_fetch.quality_checks",return_value=[]),patch("release_acceptance.quality_check",return_value=self.quality):
            with self.data() as (data,guard):
                guard.check(self.source)
                self.assertEqual(git(data,"rev-parse","HEAD"),self.source)
        # Changing the running controller itself needs a fresh protected
        # dispatch; the old invocation is not allowed to publish.
        with self.assertRaisesRegex(ValueError,"controller or other protected inputs changed"):
            r.independent_advance(self.root,self.source,live)
        # A current controller can explicitly recover the exact old data
        # through the compatibility delta, preserving all original paths.
        self.assertEqual({x["path"] for x in r.delta(self.root,self.source,live)},
                         {".github/workflows/copilot-triage.yml","internal/control/box.go","scripts/release_plan.py"})

    def test_reviewed_recovery_skill_docs_are_independent(self):
        for name in (".agents/skills/boxweave-verification/references/native-lanes.md",
                     ".agents/skills/boxweave-ci-optimization/references/changes.md"):
            path=self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text("recovery guidance only\n")
        git(self.root,"add",".");git(self.root,"commit","-qm","reviewed skill docs")
        live=git(self.root,"rev-parse","HEAD")
        r.independent_advance(self.root,self.controller,live)
        self.assertFalse(r.independent_path(".agents/skills/unknown/SKILL.md"))

    def test_product_delta_and_mode_refused(self):
        (self.root/"VERSION").write_text("1.0.2\n")
        git(self.root,"commit","-qam","product delta")
        with self.assertRaisesRegex(ValueError,"unreviewed controller delta"):r.delta(self.root,self.source,git(self.root,"rev-parse","HEAD"))
        git(self.root,"reset","--hard",self.controller)
        git(self.root,"update-index","--chmod=+x","scripts/release_plan.py")
        git(self.root,"commit","-qm","mode delta")
        with self.assertRaisesRegex(ValueError,"unreviewed controller delta"):r.delta(self.root,self.source,git(self.root,"rev-parse","HEAD"))

    def test_stale_dispatch_workflow_and_dirty_refused(self):
        for key in ("GITHUB_SHA","GITHUB_WORKFLOW_SHA"):
            with self.subTest(key=key),self.assertRaises(ValueError):
                r.verify_resume_controller(self.root,self.api,{**self.env,key:self.source})
        (self.root/"VERSION").write_text("dirty")
        with self.assertRaisesRegex(ValueError,"dirty"):r.verify_resume_controller(self.root,self.api,self.env)

    def recovery_row(self):
        claim={"format":1,"intent_id":"1"*64,"plan_sha256":"2"*64,"tag":"v1.0.1",
               "source":self.source,"dispatch_source":self.source,"run_id":11,"attempt":1}
        return {"state":"SOURCE_READY","intent_id":claim["intent_id"],"plan_sha256":claim["plan_sha256"],
                "merged_source":self.source,"plan":{"tag":claim["tag"]},"candidate_build":claim,
                "candidate_seal_sha256":"3"*64}

    def quality_rows(self,sha):
        return [{"id":12 if sha==self.controller else 13,"head_sha":sha,
                 "name":"quality-gate","app":{"id":15368},"status":"completed","conclusion":"success"}]

    def test_ordinary_recovery_admits_exact_older_claim_with_two_quality_gates(self):
        row=self.recovery_row()
        self.api.check_runs.side_effect=self.quality_rows
        before=copy.deepcopy(row)
        self.assertTrue(r.preparation_controller(self.root,row,self.controller,self.api))
        self.assertEqual([c.args[0] for c in self.api.check_runs.call_args_list],[self.controller,self.source])
        self.assertEqual(row,before)
        for missing in (self.source,self.controller):
            self.api.check_runs.side_effect=lambda sha:[] if sha==missing else self.quality_rows(sha)
            with self.subTest(missing=missing),self.assertRaisesRegex(ValueError,"quality-gate not passed"):
                r.preparation_controller(self.root,row,self.controller,self.api)
        self.api.check_runs.reset_mock()
        self.assertFalse(r.preparation_controller(self.root,{**row,"merged_source":self.controller},self.controller,self.api))
        self.api.check_runs.assert_not_called()

    def test_ordinary_recovery_rejects_wrong_claim_contract_or_unreviewed_delta(self):
        row=self.recovery_row()
        self.api.check_runs.side_effect=self.quality_rows
        wrong=copy.deepcopy(row)
        wrong["candidate_build"]["tag"]=wrong["plan"]["tag"]="v1.0.2"
        with self.assertRaisesRegex(ValueError,"VERSION"):
            r.preparation_controller(self.root,wrong,self.controller,self.api)
        wrong=copy.deepcopy(row)
        wrong["candidate_build"]["intent_id"]="4"*64
        with self.assertRaisesRegex(ValueError,"recovery claim"):
            r.preparation_controller(self.root,wrong,self.controller,self.api)
        (self.root/"scripts/native-assertion.sh").write_text("not approved")
        git(self.root,"add",".");git(self.root,"commit","-qm","unknown native change")
        current=git(self.root,"rev-parse","HEAD")
        self.api.protected_head.return_value=current
        with self.assertRaisesRegex(ValueError,"unreviewed controller delta"):
            r.preparation_controller(self.root,row,current,self.api)

    def test_ordinary_worktrees_and_original_quality_rechecked_at_visibility(self):
        row=self.recovery_row()
        env={**self.env,"BW_CONTROLLER_RECOVERY":"true"}
        quality={sha:self.quality_rows(sha) for sha in (self.source,self.controller)}
        with patch("release_artifact_fetch.quality_checks",side_effect=lambda api,sha:quality[sha]):
            with r.candidate_data(self.root,row,self.api,Mock(),env) as (data,guard):
                self.assertEqual(git(data,"rev-parse","HEAD"),self.source)
                self.assertEqual((data/"scripts/release_plan.py").read_text(),"old\n")
                self.assertEqual((self.root/"scripts/release_plan.py").read_text(),"new\n")
                self.assertEqual(r.verify_prepared_controller(self.root,row,self.api,Mock(),env,candidate_root=data)[0],guard.changes)
                guard.before_visibility()
                quality[self.source]=[{**quality[self.source][0],"id":14}]
                with self.assertRaisesRegex(ValueError,"candidate quality evidence changed"):
                    guard.before_visibility()
                (data/"VERSION").write_text("dirty")
                with self.assertRaisesRegex(ValueError,"dirty"):
                    r.verify_prepared_controller(self.root,row,self.api,Mock(),env,candidate_root=data)
            self.assertFalse(data.exists())
        import release_native_approval as n
        expected={"controller":self.controller,"controller_delta_sha256":policy.fingerprint(r.delta(self.root,self.source,self.controller))}
        self.assertEqual(n.source_context(self.root,row,env,self.api),expected)
        with self.assertRaisesRegex(ValueError,"prepared controller source changed"):
            n.source_context(self.root,row,self.env,self.api)

    def test_nonancestor_refused(self):
        git(self.root,"checkout","-q","--detach",self.source)
        (self.root/"scripts/release_plan.py").write_text("sibling\n")
        git(self.root,"commit","-qam","sibling")
        with self.assertRaisesRegex(ValueError,"ancestor"):r.delta(self.root,self.controller,git(self.root,"rev-parse","HEAD"))

class MigrationTests(unittest.TestCase):
    def setUp(self):
        f=fixture.PublicationTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        self.controller="d"*40
        f.api.head=self.controller
        self.guard=object.__new__(r.Guard)
        self.guard.root=f.root;self.guard.source_root=f.root
        self.guard.source=f.source;self.guard.controller=self.controller;self.guard.api=f.api
        self.guard.quality={"source":self.controller,"app_id":15368,"check_id":12,"conclusion":"success"}
        self.guard.changes=[{"path":"scripts/release_plan.py"}]
        self.guard.run_id=900;self.guard.attempt=1;self.guard.expected=None;self.guard.store=None
        self.guard.quality_reader=lambda:self.guard.quality
        # The original publication fixture supplies a synthetic candidate SHA.
        # Real Git ancestry/checkout proofs are tested separately above.
        def check(source):
            policy.require(source==f.source and f.api.head==self.controller,"protected controller or candidate source changed")
        self.guard.check=check
        self.addCleanup(lambda:None)

    def begin(self):
        f=self.f
        f.row=pub.begin(f.store,f.api,f.row,f.report,f.prs,f.approval,f.directory,f.root,guard=self.guard)

    def step(self):
        f=self.f;f.row=pub.advance(f.store,f.api,f.row,f.directory,f.root,f.approval,guard=self.guard)

    def test_migration_preserves_capsule_and_recovers_lost_effects(self):
        f=self.f
        self.begin()
        original=copy.deepcopy(f.row["publication"])
        migration=copy.deepcopy(f.row["controller_migrations"])
        self.assertEqual(migration[0]["claim_sha256"],policy.fingerprint(f.row["candidate_build"]))
        for effect in ("tag","draft","upload"):
            f.api.lost=effect
            with self.assertRaises(ConnectionError):self.step()
            f.reload();self.step()
        for _ in range(12):
            if f.row["publication_stage"]=="VISIBILITY_PENDING":break
            self.step()
        self.assertEqual(f.row["publication_stage"],"VISIBILITY_PENDING")
        f.api.lost="publish"
        with self.assertRaises(ConnectionError):self.step()
        f.reload();f.api.head="e"*40;f.api.allowed=False
        f.row=pub.reconcile(f.store,f.api,f.row)
        self.assertEqual(f.row["state"],"PUBLISHED")
        self.assertEqual(f.row["publication"],original)
        self.assertEqual(f.row["controller_migrations"],migration)
        self.assertEqual(f.api.calls,["tag","draft",*["upload"]*7,"publish"])

    def test_changed_controller_and_stale_journal_block_effect(self):
        f=self.f;self.begin()
        f.api.head="e"*40
        with self.assertRaises(ValueError):self.step()
        self.assertEqual(f.api.calls,[])
        f.api.head=self.controller
        self.guard.bind(f.store,f.row)
        old=f.row
        f.row=intent.transition(f.store,f.row,"PUBLISHING",publication_stage="TAG_PENDING")
        with self.assertRaisesRegex(ValueError,"stale"):self.guard.before_effect(f.source)
        self.assertEqual(f.api.calls,[])
        self.assertNotEqual(old,f.row)

    def test_migration_history_cannot_rewrite_or_change_seal(self):
        f=self.f;self.begin()
        prior=copy.deepcopy(f.row["controller_migrations"])
        wrong=copy.deepcopy(prior[0]);wrong["seal_sha256"]="0"*64
        for migrations in ([],[wrong],[*prior,wrong]):
            with self.assertRaises(ValueError):
                intent.apply_event(f.row,"PUBLISHING",{"controller_migrations":migrations})
        self.assertEqual(f.store.get(f.row["intent_id"]),f.row)

    def test_resume_entry_binds_original_report_and_finishes(self):
        f=self.f
        f.approval.update(acceptance_run_id=21,acceptance_attempt=1,
                          acceptance_dispatch_source=f.row["candidate_build"]["dispatch_source"])
        env={"BW_PUBLICATION_RESUME":f.row["intent_id"]}
        f.api.http=Mock();f.api.bind=Mock()
        def recover(actions,claim,root,directory,run_id,attempt,dispatch,*,bound_digest=None):
            self.assertEqual(bound_digest,f.row.get('candidate_seal_sha256'))
            self.assertEqual(claim,f.row["candidate_build"])
            self.assertEqual((run_id,attempt,dispatch),(21,1,f.approval["acceptance_dispatch_source"]))
            shutil.copytree(f.directory,directory)
            return f.report
        with patch.object(r,"verify_resume_controller"),patch.object(r,"candidate_data",return_value=nullcontext((f.root,self.guard))),patch.object(entry,"exact_report",side_effect=recover) as report,patch.object(http,"verified_pr_delta",return_value=f.prs):
            f.row=entry.run(f.store,f.api,Mock(),f.row,f.root,env,f.approval)
        report.assert_called_once()
        self.assertEqual(f.row["state"],"PUBLISHED")
        self.assertEqual(f.row["publication"]["acceptance_sha256"],policy.fingerprint(f.report))
        self.assertEqual(f.row["publication"]["approval"],f.approval)
        self.assertEqual(f.row["controller_migrations"][-1]["controller"],self.controller)
        self.assertEqual(f.api.tag,f.source)
        self.assertEqual(f.api.calls,["tag","draft",*["upload"]*7,"publish"])
        # Already-public result: reconcile without fetching the historical archive.
        with patch.object(r,"verify_resume_controller"),patch.object(entry,"exact_report") as report,patch.object(r,"candidate_data") as data:
            self.assertEqual(entry.run(f.store,f.api,Mock(),f.row,f.root,env,None),f.row)
        report.assert_not_called();data.assert_not_called()

    def test_ordinary_recovery_uses_current_acceptance_and_records_controller(self):
        f=self.f
        env={"BW_CONTROLLER_RECOVERY":"true","GITHUB_RUN_ID":"900","GITHUB_RUN_ATTEMPT":"1","GITHUB_SHA":self.controller}
        f.approval.update(acceptance_run_id=900,acceptance_attempt=1,acceptance_dispatch_source=self.controller)
        f.api.http=Mock();f.api.bind=Mock()
        original_claim=copy.deepcopy(f.row["candidate_build"])
        original_seal=f.row["candidate_seal_sha256"]
        def recover(actions,claim,root,directory,run_id,attempt,dispatch,*,bound_digest=None):
            self.assertEqual((run_id,attempt,dispatch),(900,1,self.controller))
            self.assertEqual(claim,original_claim)
            self.assertEqual(bound_digest,original_seal)
            shutil.copytree(f.directory,directory)
            return f.report
        with patch.object(r,"candidate_data",return_value=nullcontext((f.root,self.guard))) as data,patch.object(entry,"exact_report",side_effect=recover) as report,patch.object(http,"verified_pr_delta",return_value=f.prs):
            f.row=entry.run(f.store,f.api,Mock(),f.row,f.root,env,f.approval)
        data.assert_called_once()
        report.assert_called_once()
        self.assertEqual(f.row["state"],"PUBLISHED")
        self.assertEqual(f.row["candidate_build"],original_claim)
        self.assertEqual(f.row["candidate_seal_sha256"],original_seal)
        self.assertEqual(f.row["controller_migrations"][-1]["controller"],self.controller)
        self.assertEqual(f.api.tag,f.source)
        self.assertEqual(f.store.get(f.row["intent_id"]),f.row)

    def test_bound_seal_guard_runs_before_idempotent_return_and_refuses_stale(self):
        from release_seal_journal import bind
        f=self.f;row=f.row
        guard=Mock(side_effect=ValueError("controller gate failed"))
        with self.assertRaisesRegex(ValueError,"controller gate failed"):
            bind(f.store,row["candidate_build"],row["candidate_seal_sha256"],guard=guard)
        guard.assert_called_once_with(row)
        self.assertEqual(f.store.get(row["intent_id"]),row)
        guard=Mock()
        self.assertEqual(bind(f.store,row["candidate_build"],row["candidate_seal_sha256"],guard=guard),row)
        guard.assert_called_once_with(row)

    def test_wrong_approval_and_expired_original_stop_before_effect(self):
        f=self.f
        env={"BW_PUBLICATION_RESUME":f.row["intent_id"]}
        with patch.object(r,"verify_resume_controller"),patch.object(r,"candidate_data",return_value=nullcontext((f.root,self.guard))),patch.object(entry,"exact_report") as report:
            with self.assertRaisesRegex(ValueError,"approval does not bind"):
                entry.run(f.store,f.api,Mock(),f.row,f.root,env,{**f.approval,"intent_id":"0"*64})
            report.assert_not_called()
        self.assertEqual(f.api.calls,[])
        f.approval.update(acceptance_run_id=21,acceptance_attempt=1,
                          acceptance_dispatch_source=f.row["candidate_build"]["dispatch_source"])
        with patch.object(r,"verify_resume_controller"),patch.object(r,"candidate_data",return_value=nullcontext((f.root,self.guard))),patch.object(entry,"exact_report",side_effect=ValueError("original expired")):
            with self.assertRaisesRegex(ValueError,"expired"):
                entry.run(f.store,f.api,Mock(),f.row,f.root,env,f.approval)
        self.assertEqual(f.store.get(f.row["intent_id"]),f.row)
        self.assertEqual(f.api.calls,[])

    def test_partial_legacy_publication_migration(self):
        f=self.f;f.api.head=f.source;f.begin();f.step()
        before=copy.deepcopy(f.row["publication"])
        f.api.head=self.controller
        facts=self.guard.facts(f.row,f.approval)
        f.row=intent.transition(f.store,f.row,"PUBLISHING",**facts)
        self.step()
        self.assertEqual(f.row["publication"],before)
        self.assertEqual(f.api.calls,["tag","draft"])

class AdapterGuardTests(unittest.TestCase):
    def test_quality_drift_blocks_visibility(self):
        guard=object.__new__(r.Guard)
        guard.quality={"check_id":1}
        guard.quality_reader=lambda:{"check_id":2}
        with self.assertRaisesRegex(ValueError,"quality evidence changed"):
            guard.before_visibility()

    def test_guard_rechecks_before_tag_and_visibility_write(self):
        h=Mock();p=http.Publisher(h,{"fixture":True},Mock())
        p.require_authorized=Mock()
        p.find_release=Mock(return_value=None);p.read_tag=Mock(return_value=None)
        guard=Mock();guard.before_effect.side_effect=ValueError("stale controller")
        p.controller_guard=guard
        with self.assertRaisesRegex(ValueError,"stale controller"):p.create_tag("v1.0.1","a"*40)
        h.json.assert_not_called()
        p.bind({"source":"a"*40,"prerelease":False,"files":{"x":{"size":1,"sha256":policy.fingerprint("x")}}},42)
        inv={"x":{"id":1,"state":"uploaded","size":1}}
        p._draft=Mock(return_value=inv)
        with patch("release_publication.verify_assets"):
            with self.assertRaisesRegex(ValueError,"stale controller"):p.publish_draft(42,True)
        h.json.assert_not_called()

if __name__=="__main__":unittest.main()
