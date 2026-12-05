"""Exact CI census and route diagnostics; fixtures are not hosted proof."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import ci_run_report as ci
from ci_read_metrics import Metrics

SOURCE="a"*40
BASE="b"*40
PR=224
RUN=42
ROOT=Path(__file__).resolve().parents[1]
REPO={"id":ci.REPO_ID,"full_name":ci.REPO}
START="2026-12-04T20:00:00Z"
END="2026-12-04T20:01:00Z"


def run(path=ci.DAG,attempt=1,status="completed",conclusion="success"):
    return {"id":RUN,"run_attempt":attempt,"head_sha":SOURCE,"event":"pull_request",
            "path":path,"status":status,"conclusion":conclusion,"repository":REPO,
            "head_repository":REPO,"head_branch":"topic",
            "created_at":START,"updated_at":END,
            "pull_requests":[{"number":PR,"head":{"sha":SOURCE,"repo":REPO},
                              "base":{"sha":BASE,"ref":"v1","repo":REPO}}]}


def job(name="s2-native-blackbox",jid=100,attempt=1,conclusion="success",status="completed"):
    return {"id":jid,"name":name,"run_id":RUN,"run_attempt":attempt,"head_sha":SOURCE,
            "status":status,"conclusion":conclusion,
            "created_at":START,"started_at":START,"completed_at":END,
            "steps":[{"number":1,"name":"Exact Scoped S2 evidence across original successful native jobs",
                      "status":status,"conclusion":conclusion,"started_at":START,"completed_at":END}]}


def snapshot(r,groups,inventory="EXACT_HEAD_RUN_CENSUS"):
    return {"format":1,"repository":ci.REPO,"source":SOURCE,"event":r["event"],
            "inventory":inventory,"total_count":1,
            "runs":[{"run":r,"attempts":[{"attempt":i+1,"total_count":len(rows),"jobs":rows}
                                        for i,rows in enumerate(groups)]}]}


class DiagnosticTests(unittest.TestCase):
    def evaluate(self,s,**kwargs):
        return ci.report(s,SOURCE,s["event"],pr=PR,base=BASE,**kwargs)

    def test_latest_failure_is_not_old_success_and_time_all_attempts(self):
        s=snapshot(run(attempt=2,conclusion="failure"),
                   [[job(),job("unaffected",101)],[job(jid=102,attempt=2,conclusion="failure")]])
        r=self.evaluate(s)["runs"][0]
        self.assertEqual(r["association"],"EXACT_CURRENT_ASSOCIATION")
        self.assertEqual(r["observed_runner_minutes"],3)
        self.assertEqual(len(r["original_executions"]),3)
        selected={j["name"]:j for j in r["jobs"]}
        self.assertEqual(selected["s2-native-blackbox"]["verdict"],"FAIL")
        self.assertEqual(selected["s2-native-blackbox"]["attempt"],2)
        self.assertEqual(selected["unaffected"]["attempt"],1)
        self.assertIn("original",selected["s2-native-blackbox"]["diagnosis"]["next"])

    def test_retained_job_records_do_not_double_count_or_bind_logs(self):
        old=job("unaffected",101)
        old.update(runner_group_id=0,runner_group_name="GitHub Actions",runner_id=1001)
        copy={**deepcopy(old),"id":103,"run_attempt":2,"created_at":"2026-12-04T20:03:00Z","runner_group_id":None}
        skipped=job("optional",104,conclusion="skipped")
        skipped.update(steps=[],runner_id=None,completed_at="2026-12-04T19:59:59Z")
        skip_copy={**deepcopy(skipped),"id":105,"run_attempt":2,
                   "created_at":"2026-12-04T20:03:00Z","started_at":"2026-12-04T20:03:00Z"}
        new=job(jid=102,attempt=2,conclusion="failure")
        s=snapshot(run(attempt=2,conclusion="failure"),[[job(),old,skipped],[new,copy,skip_copy]])
        result=self.evaluate(s)["runs"][0]
        self.assertEqual(result["observed_runner_minutes"],3)
        self.assertEqual(len(result["original_executions"]),4)
        self.assertEqual(len(result["retained_job_aliases"]),2)
        self.assertEqual({x["original_job_id"] for x in result["retained_job_aliases"]},{101,104})
        self.assertEqual(next(x for x in result["jobs"] if x["name"]=="unaffected")["id"],101)
        with self.assertRaisesRegex(ValueError,"foreign or duplicate"):
            self.evaluate(s,metric_records=[ci.observe_log("",RUN,103,2)])
        copy["steps"]=[]
        with self.assertRaisesRegex(ValueError,"unbound retained"):
            self.evaluate(s)

    def test_pending_and_skipped_not_pass(self):
        r=run(status="in_progress",conclusion=None)
        s=snapshot(r,[[job(conclusion=None,status="in_progress"),job("optional",101,conclusion="skipped")]])
        route={"scope":"FULL","native_dag":True,"native_jobs":{"s2-native-blackbox":"REQUIRED",
                     "optional":"OPTIONAL","missing":"REQUIRED"},"expected_workflows":{}}
        data=self.evaluate(s,route=route)["runs"][0]
        rows={x["name"]:x for x in data["jobs"]}
        self.assertEqual(rows["s2-native-blackbox"]["verdict"],"PENDING")
        self.assertEqual(rows["optional"]["verdict"],"SKIPPED_BY_SCOPE")
        self.assertEqual(rows["missing"]["verdict"],"PENDING_NOT_OBSERVED")
        self.assertEqual(data["observed_runner_minutes"],0)
        self.assertEqual(data["untimed_jobs"],1)

    def test_historical_association_is_separate_from_original_state(self):
        r=run(conclusion="failure")
        r["pull_requests"][0]["head"]["sha"]="c"*40
        s=snapshot(r,[[job(conclusion="failure")]])
        data=self.evaluate(s)["runs"][0]
        self.assertEqual(data["association"],"LIVE_HEAD_CHANGED")
        self.assertEqual(data["state"],"FAIL")
        r["pull_requests"][0]["head"]["sha"]=SOURCE
        r["pull_requests"][0]["base"]["sha"]="d"*40
        self.assertEqual(self.evaluate(s)["runs"][0]["association"],"LIVE_BASE_CHANGED")

    def test_foreign_duplicate_incomplete_inventory_refused(self):
        base=snapshot(run(),[[job()]])
        changes=[
            lambda s:s.update(total_count=2),
            lambda s:s["runs"][0]["run"].update(head_sha="c"*40),
            lambda s:s["runs"][0]["run"].update(repository={"id":1,"full_name":ci.REPO}),
            lambda s:s["runs"][0]["attempts"][0].update(total_count=2),
            lambda s:s["runs"][0]["attempts"][0]["jobs"][0].update(run_id=999),
            lambda s:s["runs"][0]["attempts"][0]["jobs"][0].update(run_attempt=2),
            lambda s:s["runs"][0]["attempts"][0]["jobs"][0].update(head_sha="d"*40),
            lambda s:s["runs"][0]["run"].update(run_attempt=2),
        ]
        for change in changes:
            s=deepcopy(base);change(s)
            with self.assertRaises(ValueError):
                self.evaluate(s)
        s=snapshot(run(),[[job(),job("duplicate",100)]])
        with self.assertRaises(ValueError):
            self.evaluate(s)

    def test_explicit_subset_does_not_infer_absence_and_census_does(self):
        route={"expected_workflows":{ci.QUALITY:"REQUIRED",ci.FORWARD:"NOT_TRIGGERED",ci.DAG:"EXPECTED"}}
        s=snapshot(run(),[[job()]],"EXPLICIT_RUN")
        self.assertEqual(self.evaluate(s,route=route)["workflow_checks"],[])
        s["inventory"]="EXACT_HEAD_RUN_CENSUS"
        rows={x["path"]:x["state"] for x in self.evaluate(s,route=route)["workflow_checks"]}
        self.assertEqual(rows,{ci.QUALITY:"MISSING",ci.FORWARD:"NOT_TRIGGERED_BY_SCOPE",ci.DAG:"OBSERVED"})

    def test_metrics_and_stage_bound_to_original_attempt(self):
        m=Metrics()
        m.add("actions-metadata","authenticated","attempts",6)
        log="2026-12-04T20:00:00Z CI_READ_METRICS="+json.dumps(m.report())+"\n"
        log+="N2_STAGE_END=lane-specific elapsed_s=19 rc=0\n"
        log+="exact producer PR association head mismatch: secret-token\n"
        obs=ci.observe_log(log,RUN,100,1)
        self.assertNotIn("secret-token",json.dumps(obs))
        s=snapshot(run(),[[job()]])
        result=self.evaluate(s,metric_records=[obs])
        self.assertEqual(result["supplied_job_observation_count"],1)
        self.assertEqual(result["metrics"]["rows"][0]["attempts"],6)
        self.assertEqual(result["runs"][0]["jobs"][0]["stage_timings"][0]["elapsed_s"],19)
        self.assertEqual(result["runs"][0]["jobs"][0]["supplied_log_category"],"EXACT_SOURCE_OR_ASSOCIATION_DRIFT")
        for invalid in ([dict(obs,attempt=2)],[obs,obs],[dict(obs,diagnosis="unsafe-text")]):
            with self.assertRaises(ValueError):
                self.evaluate(s,metric_records=invalid)

    def test_live_complete_multi_page_capture_and_race(self):
        r=run()
        jobs=[job("lane-"+str(i),i+100) for i in range(101)]
        def get(path):
            if path=="actions/runs/42":
                return deepcopy(r)
            if "/attempts/1/jobs" in path:
                return {"total_count":101,"jobs":deepcopy(jobs[100:] if "&page=2" in path else jobs[:100])}
            raise AssertionError(path)
        api=Mock()
        api.request.side_effect=get
        s=ci.capture(api,SOURCE,"pull_request",RUN)
        self.assertEqual(api.request.call_count,6)
        self.assertEqual(len(self.evaluate(s)["runs"][0]["jobs"]),101)
        calls=0
        def race(path):
            nonlocal calls
            result=get(path)
            if path=="actions/runs/42":
                calls+=1
                if calls==2:result["run_attempt"]=2
            return result
        api.request.side_effect=race
        with self.assertRaisesRegex(ValueError,"run changed"):
            ci.capture(api,SOURCE,"pull_request",RUN)

    def test_exact_head_census_reuses_initial_list_and_reobserves(self):
        r=run()
        api=Mock()
        def get(path):
            if path.startswith("actions/runs?"):
                return {"total_count":1,"workflow_runs":[deepcopy(r)]}
            if path=="actions/runs/42/attempts/1/jobs?per_page=100":
                return {"total_count":1,"jobs":[job()]}
            if path=="actions/runs/42":
                return deepcopy(r)
            raise AssertionError(path)
        api.request.side_effect=get
        result=ci.capture(api,SOURCE,"pull_request")
        self.assertEqual(api.request.call_count,3)
        self.assertEqual(result["runs"][0]["run"],r)
        for update in ({"status":"in_progress"},{"run_attempt":2},{"pull_requests":[]},
                       {"head_branch":"other"},{"workflow_id":99}):
            api.request.side_effect=lambda path: {**get(path),**update} if path=="actions/runs/42" else get(path)
            with self.assertRaisesRegex(ValueError,"run changed"):
                ci.capture(api,SOURCE,"pull_request")

    def test_ci_summary_reuses_observed_jobs_and_is_non_authoritative(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"summary.md"
            ci.write_observed_dag_summary(run(status="in_progress",conclusion=None),
                                          [job()],summary_path=path)
            self.assertIn("CI diagnostic (advisory)",path.read_text())
            self.assertIn("PENDING",path.read_text())
            self.assertIn("not billing",path.read_text())
            ci.write_observed_dag_summary({},[],summary_path=path)
            self.assertIn("PENDING",path.read_text())

    def test_original_run_id_must_match_request(self):
        api=Mock()
        api.request.return_value=run()
        with self.assertRaisesRegex(ValueError,"explicit run ID"):
            ci.capture(api,SOURCE,"pull_request",999)


class CommittedRoutes(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.git("init","-q")
        self.git("config","user.name","Fixture")
        self.git("config","user.email","fixture@example.invalid")
        for path in (ci.QUALITY,ci.DAG,ci.FORWARD,ci.S25,ci.N2):
            p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text((ROOT/path).read_text())
        (self.root/"README.md").write_text("original\n")
        self.git("add",".");self.git("commit","-qm","base")
        self.base=self.git("rev-parse","HEAD")

    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.root),*args],text=True).strip()

    def change(self,name):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("changed\n")
        self.git("add",".");self.git("commit","-qm",name)
        return self.git("rev-parse","HEAD")

    def test_docs_full_and_forward_exact_commit_routes(self):
        doc=self.change("README.md")
        r=ci.routes(self.root,doc,"pull_request",self.base)
        self.assertEqual(r["scope"],"DOCS_ONLY")
        self.assertEqual(r["expected_workflows"][ci.DAG],"NOT_TRIGGERED")
        self.assertEqual(r["expected_workflows"][ci.FORWARD],"NOT_TRIGGERED")
        self.assertEqual(ci.expected_jobs(ci.QUALITY,r,"pull_request",True)["distribution / v1-linux-amd64-cgobuild"],"SKIP_BY_SCOPE")
        self.assertEqual(ci.expected_jobs(ci.QUALITY,r,"pull_request",True)["distribution-build / v1-linux-amd64-cgobuild"],"SKIP_BY_SCOPE")
        source=self.change("internal/native/forward.go")
        r=ci.routes(self.root,source,"pull_request",self.base)
        self.assertEqual(r["scope"],"FULL")
        self.assertTrue(r["parallel_distribution"])
        jobs=ci.expected_jobs(ci.QUALITY,r,"pull_request",True)
        self.assertEqual(jobs["distribution-build / v1-linux-amd64-cgobuild"],"REQUIRED")
        self.assertEqual(jobs["distribution-build / v1-linux-arm64-cgobuild"],"REQUIRED")
        self.assertEqual(jobs["distribution / v1-linux-amd64-cgobuild"],"SKIP_BY_SCOPE")
        self.assertEqual(jobs["distribution / v1-exact-source-two-arch-manifest"],"REQUIRED")
        self.assertEqual(jobs["distribution-build / v1-exact-source-two-arch-manifest"],"SKIP_BY_SCOPE")
        self.assertEqual(jobs["distribution-build / v1-candidate-prebuild-verdict"],"REQUIRED")
        historical=ci.expected_jobs(ci.QUALITY,{**r,"parallel_distribution":False},"pull_request",True)
        self.assertEqual(historical["distribution / v1-linux-amd64-cgobuild"],"REQUIRED")
        self.assertNotIn("distribution-build / v1-linux-amd64-cgobuild",historical)
        self.assertEqual(r["expected_workflows"][ci.DAG],"EXPECTED")
        self.assertEqual(r["expected_workflows"][ci.FORWARD],"EXPECTED")
        self.assertEqual(len(r["native_jobs"]),35)
        self.assertEqual(sum(v=="REQUIRED" for v in ci.expected_jobs(ci.DAG,r,"pull_request",True).values()),34)
        self.assertEqual(sum(v=="SKIP_BY_SCOPE" for v in ci.expected_jobs(ci.DAG,r,"pull_request",False).values()),34)
        # Uncommitted changes must not change the historical route.
        (self.root/ci.DAG).write_text("dirty\n")
        self.assertEqual(ci.routes(self.root,source,"pull_request",self.base),r)

    def test_pr_push_rc_manual_and_historical_entrypoints(self):
        for ref,expected in (("v1",{ci.QUALITY:"EXPECTED"}),
                             ("feat/v1-normal",{}),
                             ("feat/v1-s1-foundation-20261108",{ci.QUALITY:"EXPECTED"}),
                             ("release/v1.0.3-rc.1",{ci.DIST:"EXPECTED",ci.N2:"EXPECTED"})):
            self.assertEqual(ci.routes(self.root,self.base,"push",ref=ref)["expected_workflows"],expected)
        self.assertEqual(ci.routes(self.root,self.base,"workflow_dispatch")["scope"],"MANUAL_CONDITIONAL")
        self.assertEqual(ci.routes(self.root,self.base,"issue_comment")["expected_workflows"],{})
        q=(ROOT/ci.QUALITY).read_text()
        self.assertNotIn('"feat/v1-*"',q)
        self.assertIn("distribution:",q)
        self.assertIn("inputs.distribution == true",q)
        self.assertIn("!startsWith(github.ref, 'refs/heads/release/')",q)
        unified=(ROOT/ci.UNIFIED).read_text()
        self.assertIn("cancel-in-progress: false",unified)
        self.assertNotIn("cancel-in-progress: true",unified)


if __name__=="__main__":
    unittest.main()
