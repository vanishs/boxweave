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

    def test_draft_feedback_diagnosis_never_grants_acceptance(self):
        draft=job("quality-gate",conclusion="failure")
        checks=("Verify exact candidate source",
                "Determine verified lightweight vs full CI scope",
                "Complete offline Python regression (clean runner)",
                "Verify Go source builds")
        draft["steps"]=[{"number":i,"name":name,"status":"completed","conclusion":conclusion,
                        "started_at":START,"completed_at":END}
                       for i,(name,conclusion) in enumerate(
                           [(name,"success") for name in checks]+[
                               ("Full Go race regression tests","skipped"),
                               ("Draft source feedback is not final acceptance","failure")],1)]
        r=run(ci.QUALITY,conclusion="failure")
        report=self.evaluate(snapshot(r,[[draft]]))
        row=report["runs"][0]["jobs"][0]
        self.assertEqual(row["verdict"],"FAIL")
        self.assertEqual(row["diagnosis"]["category"],"DRAFT_ACCEPTANCE_DEFERRED")
        self.assertIn("deferred final acceptance",ci.markdown_report(report))
        for changed in (0,2,4):
            bad=deepcopy(draft)
            bad["steps"][changed]["conclusion"]="failure"
            row=self.evaluate(snapshot(r,[[bad]]))["runs"][0]["jobs"][0]
            self.assertEqual(row["verdict"],"FAIL")
            self.assertNotEqual(row["diagnosis"]["category"],"DRAFT_ACCEPTANCE_DEFERRED")
        ready=deepcopy(draft)
        ready["conclusion"]="success"
        ready["steps"][-2]["conclusion"]="success"
        ready["steps"][-1]["conclusion"]="skipped"
        rr={**run(ci.QUALITY),"id":43}
        ready.update(id=101,run_id=43)
        both=snapshot(r,[[draft]])
        both["runs"]+=snapshot(rr,[[ready]])["runs"]
        both["total_count"]=2
        results=self.evaluate(both,route={"scope":"FULL","expected_workflows":{ci.QUALITY:"REQUIRED"}})
        self.assertEqual(results["workflow_checks"][0]["state"],"AMBIGUOUS")
        self.assertEqual([x["state"] for x in results["runs"]],["FAIL","REPORTED_SUCCESS"])
        self.assertEqual(results["original_execution_count"],2)

    def test_native_draft_scope_log_is_observation_not_pass(self):
        literal="CI_NONRELEASE_NATIVE_SCOPE=DEFERRED_DRAFT_FINAL_ACCEPTANCE (actual native acceptance NOT_RUN here)"
        obs=ci.observe_log("2026-12-11T16:45:43.4951923Z "+literal,RUN,100,1)
        self.assertEqual(obs["diagnosis"],"NATIVE_DRAFT_NOT_RUN")
        self.assertIsNone(ci.observe_log("echo "+literal,RUN,100,1)["diagnosis"])
        self.assertIsNone(ci.observe_log(literal+" extra",RUN,100,1)["diagnosis"])
        s=snapshot(run(),[[job("release-version-scope"),job("s2-native-blackbox",101,conclusion="skipped")]])
        route={"scope":"FULL","native_dag":True,"native_jobs":{"release-version-scope":"OPTIONAL",
                     "s2-native-blackbox":"REQUIRED"},"expected_workflows":{}}
        result=self.evaluate(s,route=route,metric_records=[obs])
        rows={x["name"]:x for x in result["runs"][0]["jobs"]}
        self.assertEqual(rows["release-version-scope"]["supplied_log_category"],"NATIVE_DRAFT_NOT_RUN")
        self.assertEqual(rows["s2-native-blackbox"]["verdict"],"REQUIRED_SKIPPED")
        self.assertIn("draft Native NOT_RUN",ci.markdown_report(result))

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

    def test_current_pr_observation_separates_supersession_from_verdict_and_cost(self):
        r=run(conclusion="failure")
        s=snapshot(r,[[job(conclusion="failure"),job("aborted",101,conclusion="cancelled")]])
        current={"number":PR,"state":"open","head":"c"*40,"base":BASE,"head_repository_id":ci.REPO_ID}
        s["current_pr"]=current
        data=self.evaluate(s)
        observed=data["runs"][0]
        self.assertEqual(observed["current_pr_relevance"],"SUPERSEDED_HEAD")
        self.assertEqual(observed["state"],"FAIL")
        self.assertEqual(observed["execution_s_by_state"],{"FAIL":60,"CANCELLED":60})
        self.assertIn("SUPERSEDED_HEAD",ci.markdown_report(data))
        for changes,expected in (({"head":SOURCE,"base":"d"*40},"STALE_BASE"),
                                 ({"head":SOURCE,"state":"closed"},"PR_CLOSED"),
                                 ({"head":SOURCE},"CURRENT_HEAD_BASE_OBSERVED"),
                                 ({"head":SOURCE,"head_repository_id":1},"FOREIGN_PR_UNVERIFIED")):
            s["current_pr"]={**current,**changes}
            self.assertEqual(self.evaluate(s)["runs"][0]["current_pr_relevance"],expected)
        s["current_pr"]={**current,"number":PR+1}
        with self.assertRaises(ValueError):self.evaluate(s)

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
        self.assertEqual(result["runs"][0]["supplied_read_totals"],
                         {"http_attempts":6,"response_bytes":None,"signed_download_bytes":None,"legacy_commands":None})
        self.assertEqual(result["runs"][0]["log_coverage"]["with_http_records"],1)
        self.assertEqual(result["runs"][0]["jobs"][0]["stage_timings"][0]["elapsed_s"],19)
        self.assertEqual(result["runs"][0]["jobs"][0]["supplied_log_category"],"EXACT_SOURCE_OR_ASSOCIATION_DRIFT")
        for invalid in ([dict(obs,attempt=2)],[obs,obs],[dict(obs,diagnosis="unsafe-text")]):
            with self.assertRaises(ValueError):
                self.evaluate(s,metric_records=invalid)

    def test_source_architecture_markers_are_advisory_and_bound_to_job(self):
        raw=("2026-12-12T07:33:02.6393773Z CI_ARCHITECTURE_REGRESSION=EXECUTE arch=arm64 elapsed_s=0.154\n"
             "CI_ARCHITECTURE_FALLBACK=RUNNER_ENVIRONMENT\n"
             "CI_ARCHITECTURE_RECORD_REFUSED=RECORD_INPUTS_MISSING\n"
             "CI_ARCHITECTURE_ORIGINAL_RETAINED=false\n"
             "CI_CANDIDATE_COMPILE_SECONDS=60.021\n"
             "CI_CANDIDATE_LICENSE_SMOKE_SECONDS=1.879\n"
             "echo CI_CANDIDATE_COMPILE_SECONDS=999\n")
        obs=ci.observe_log(raw,RUN,100,1)
        self.assertEqual(obs["source_build"]["architecture"],{"mode":"EXECUTE","arch":"arm64","prepare_s":0.154})
        self.assertIs(obs["source_build"]["retained"],False)
        arch=job("distribution-build / v1-linux-arm64-cgobuild")
        arch["steps"][0]["name"]=ci.ARCH_TEST
        s=snapshot(run(ci.QUALITY),[[arch]])
        result=self.evaluate(s,metric_records=[obs])
        self.assertIn("compile 60.021 s",ci.markdown_report(result))
        self.assertIn("receipt retention False",ci.markdown_report(result))
        arch["name"]="distribution-build / v1-linux-amd64-cgobuild"
        with self.assertRaisesRegex(ValueError,"another job"):
            self.evaluate(s,metric_records=[obs])
        for bad in (raw+"CI_CANDIDATE_COMPILE_SECONDS=1\n","CI_ARCHITECTURE_FALLBACK=SECRET_TEXT\n"):
            with self.assertRaises(ValueError):ci.observe_log(bad,RUN,100,1)
        self.assertEqual(ci.source_build_observations("STATIC_SOURCE_CHECK race REUSED\n"),
                         {"static_groups":{"race":"REUSED"}})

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

    def test_parallel_timing_intervals_and_union(self):
        def timed(name,jid,start,end,created=START):
            j=job(name,jid)
            j.update(created_at=created,started_at=start,completed_at=end)
            j["steps"]=[]
            return j
        def t(sec):
            return "2026-12-04T20:00:%02dZ"%sec
        q=timed("quality-gate",100,t(5),t(30))
        scope=timed("distribution-build / v1-candidate-change-scope",101,t(4),t(8))
        amd=timed("distribution-build / v1-linux-amd64-cgobuild",102,t(10),t(24))
        arm=timed("distribution-build / v1-linux-arm64-cgobuild",103,t(12),t(26))
        verdict=timed("distribution-build / v1-candidate-prebuild-verdict",104,t(27),t(28))
        join=timed("distribution / v1-candidate-change-scope",105,t(34),t(36))
        source=timed("distribution / v1-source-quality-release-tooling",106,t(37),t(40))
        manifest=timed("distribution / v1-exact-source-two-arch-manifest",107,t(42),t(44))
        route={"combined":True,"parallel_distribution":True,"scope":"FULL"}
        r=self.evaluate(snapshot(run(ci.QUALITY),[[q,scope,amd,arm,verdict,join,source,manifest]]),
                        route=route)["runs"][0]
        by={x["id"]:x for x in r["original_executions"]}
        self.assertEqual(by[102]["timing"]["dependency_to_start_s"],2)
        self.assertEqual(by[102]["created_to_start_s"],10)
        self.assertEqual(by[102]["timing"]["run_created_to_dependency_s"],8)
        self.assertEqual(by[105]["timing"]["dependency_to_start_s"],4)
        self.assertEqual(by[105]["timing"]["dependency_job_ids"],[100,104])
        self.assertEqual(by[107]["timing"]["dependency_to_start_s"],2)
        self.assertEqual(by[100]["timing"]["dependency_state"],"ROOT_NO_JOB_DEPENDENCIES")
        self.assertIsNone(by[100]["timing"]["runner_queue_s"])
        self.assertIsNone(by[105]["timing"]["approval_wait_s"])
        self.assertEqual(r["execution_window"],{"first_execution_to_last_completion_s":40,
                         "execution_union_s":33,"max_concurrent_completed_jobs":3})
        self.assertEqual(r["log_coverage"],{"observed":0,"executions":8,"with_http_records":0})
        summary=ci.markdown_report({"source":SOURCE,"event":"pull_request","runs":[r]})
        self.assertIn("Peak overlap",summary)
        self.assertIn("Runner queue and approval wait are unknown",summary)
        self.assertIn("job/100",summary)

    def test_timing_unknown_missing_rerun_skipped_and_contradiction(self):
        r=run(ci.DAG)
        producer=job("native-build",101)
        lane=job("n2-mapped / installed-lifecycle (scoped)",102)
        route={"native_dag":True,"native_jobs":{producer["name"]:"OPTIONAL",lane["name"]:"REQUIRED"}}
        data=self.evaluate(snapshot(r,[[producer,lane]]),route=route)["runs"][0]
        row=next(x for x in data["jobs"] if x.get("id")==102)
        self.assertEqual(row["timing"]["dependency_state"],"TIMESTAMP_CONTRADICTION")
        self.assertIsNone(row["timing"]["dependency_to_start_s"])
        data=self.evaluate(snapshot(r,[[lane]]),route=route)["runs"][0]
        self.assertEqual(next(x for x in data["jobs"] if x.get("id")==102)["timing"]["dependency_state"],
                         "INCOMPLETE_DEPENDENCIES")
        data=self.evaluate(snapshot(r,[[lane]]))["runs"][0]
        self.assertEqual(data["jobs"][0]["timing"]["dependency_state"],"UNKNOWN_ROUTE")
        skipped=job("optional",103,conclusion="skipped")
        skipped.update(steps=[],completed_at="2026-12-04T19:59:59Z")
        data=self.evaluate(snapshot(r,[[skipped]]),route=route)["runs"][0]
        self.assertIsNone(data["execution_window"]["first_execution_to_last_completion_s"])
        self.assertEqual(data["original_executions"][0]["timing"]["dependency_state"],"NOT_EXECUTED")
        later=job(lane["name"],104,attempt=2)
        data=self.evaluate(snapshot(run(ci.DAG,attempt=2),[[producer,lane],[later]]),route=route)["runs"][0]
        self.assertTrue(all(x["timing"]["dependency_state"]=="RERUN_UNKNOWN" for x in data["original_executions"]))

    def test_observed_skipped_matrix_placeholder(self):
        placeholder="distribution / v1-linux-${{ matrix.goarch }}-cgobuild"
        r=run(ci.QUALITY)
        route={"scope":"FULL","combined":True,"parallel_distribution":True}
        data=self.evaluate(snapshot(r,[[job(placeholder,101,conclusion="skipped")]]),route=route)["runs"][0]
        rows={x["name"]:x for x in data["jobs"]}
        self.assertEqual(rows[placeholder]["verdict"],"SKIPPED_BY_SCOPE")
        self.assertNotIn("distribution / v1-linux-amd64-cgobuild",rows)
        self.assertIn("distribution-build / v1-linux-amd64-cgobuild",rows)

    def test_capture_reads_current_pr_only_when_explicitly_requested(self):
        r=run()
        pr={"number":PR,"state":"open","head":{"sha":"c"*40,"repo":REPO},
            "base":{"sha":BASE,"repo":REPO,"ref":"v1"},"body":"not retained"}
        api=Mock()
        api.request.side_effect=[r,{"total_count":1,"jobs":[job()]},r,pr]
        result=ci.capture(api,SOURCE,"pull_request",RUN,pr=PR)
        self.assertEqual(api.request.call_args_list[-1].args,("pulls/"+str(PR),))
        self.assertEqual(result["current_pr"]["head"],"c"*40)
        self.assertNotIn("body",result["current_pr"])
        self.assertEqual(self.evaluate(result)["runs"][0]["current_pr_relevance"],"SUPERSEDED_HEAD")
        with self.assertRaises(ValueError):ci.pr_observation({**pr,"number":PR+1},PR)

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
        for path in (ci.QUALITY,ci.DAG,ci.FORWARD,ci.S25,ci.N2,ci.SCHEMA):
            p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text((ROOT/path).read_text())
        (self.root/"README.md").write_text("original\n")
        (self.root/"dev").mkdir()
        (self.root/"dev/doc_audit.py").write_text("original\n")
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
        self.assertEqual(r["expected_workflows"][ci.DAG],"EXPECTED")
        self.assertEqual(ci.expected_jobs(ci.DAG,r,"pull_request",True)["s2-native-blackbox"],"CONDITIONAL")
        self.assertEqual(r["expected_workflows"][ci.FORWARD],"EXPECTED")
        self.assertEqual(r["expected_workflows"][ci.SCHEMA],"EXPECTED")
        self.assertEqual(ci.expected_jobs(ci.FORWARD,r,"pull_request",True)["install-policy (fresh)"],"CONDITIONAL")
        self.assertEqual(ci.expected_jobs(ci.SCHEMA,r,"pull_request",True),
                         {"impact-scope":"REQUIRED","baseline (fresh-v10)":"CONDITIONAL"})
        self.assertEqual(ci.expected_jobs(ci.FORWARD,r,"pull_request",True),
                         {"impact-scope":"REQUIRED",**dict.fromkeys(
                             ("install-policy (fresh)",),
                             "CONDITIONAL")})
        historical={**r,"specialty_jobs":{}}
        self.assertIn("upgrade_120",ci.expected_jobs(ci.SCHEMA,historical,"pull_request",True))
        self.assertIn("install-policy (compression-upgrade)",ci.expected_jobs(ci.FORWARD,historical,"pull_request",True))
        self.assertEqual(ci.expected_jobs(ci.QUALITY,r,"pull_request",True)["distribution / v1-linux-amd64-cgobuild"],"SKIP_BY_SCOPE")
        self.assertEqual(ci.expected_jobs(ci.QUALITY,r,"pull_request",True)["distribution-build / v1-linux-amd64-cgobuild"],"CONDITIONAL")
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
        # Compare the complete committed PR job inventory with the
        # independently validated lane manifest; a new lane must not
        # require hand-maintaining three aggregate counts in this test.
        from ci_native_modes import modes
        expected_lanes = set(modes("pr"))
        native_jobs = r["native_jobs"]
        required_jobs = {"s25 / s25-scoped-nested-startup-and-lifecycle", "s2-native-blackbox"}
        optional_jobs = {"native-build", "release-version-scope"}
        lane_jobs = set(native_jobs) - required_jobs - optional_jobs
        actual_lanes = [name.split(" / installed-lifecycle (",1)[1][:-1] for name in lane_jobs]
        self.assertEqual(len(actual_lanes),len(set(actual_lanes)))
        self.assertEqual(set(actual_lanes),expected_lanes)
        self.assertEqual(native_jobs, {**dict.fromkeys(lane_jobs|required_jobs,"REQUIRED"),
                                      **dict.fromkeys(optional_jobs,"OPTIONAL")})
        self.assertIn("n2-independent / installed-lifecycle (scoped-unknown-lab)",lane_jobs)
        self.assertEqual(ci.observed_dependencies(ci.DAG,r,"native-build",{}),["release-version-scope"])
        for lane in ("scoped", "scoped-s2-native"):
            name = "n2-critical / installed-lifecycle (" + lane + ")"
            self.assertIn(name, lane_jobs)
            self.assertEqual(ci.observed_dependencies(ci.DAG,r,name,{}),["release-version-scope"])
            self.assertIn(name, ci.observed_dependencies(ci.DAG,r,"s2-native-blackbox",{}))
        self.assertEqual(ci.observed_dependencies(ci.DAG,r,"n2-mapped / installed-lifecycle (scoped-create-ack)",{}),
                         ["release-version-scope", "native-build"])

        self.assertEqual(ci.observed_dependencies(ci.DAG,r,"s2-native-blackbox",{})[0],"release-version-scope")
        self.assertEqual({k for k,v in ci.expected_jobs(ci.DAG,r,"pull_request",True).items()
                          if v=="REQUIRED"},lane_jobs|required_jobs)
        self.assertEqual({k for k,v in ci.expected_jobs(ci.DAG,r,"pull_request",False).items()
                          if v=="SKIP_BY_SCOPE"},lane_jobs|required_jobs)
        # Uncommitted changes must not change the historical route.
        (self.root/ci.DAG).write_text("dirty\n")
        self.assertEqual(ci.routes(self.root,source,"pull_request",self.base),r)

    def test_independent_python_candidate_scope_is_conditional(self):
        source=self.change("dev/doc_audit.py")
        route=ci.routes(self.root,source,"pull_request",self.base)
        self.assertEqual(route["scope"],"INDEPENDENT_CONDITIONAL")
        self.assertEqual(ci.expected_jobs(ci.QUALITY,route,"pull_request",True)["quality-gate"],"REQUIRED")
        self.assertEqual(ci.expected_jobs(ci.QUALITY,route,"pull_request",True)["distribution-build / v1-linux-amd64-cgobuild"],"CONDITIONAL")
        self.assertEqual(ci.expected_jobs(ci.DAG,route,"pull_request",True)["s2-native-blackbox"],"CONDITIONAL")
        self.assertEqual(ci.expected_jobs(ci.SCHEMA,route,"pull_request",True)["baseline (fresh-v10)"],"CONDITIONAL")
        mixed=self.change("internal/native/fixture.go")
        self.assertEqual(ci.routes(self.root,mixed,"pull_request",self.base)["scope"],"FULL")

    def test_exact_raw_delta_refuses_new_independent_mode_and_non_docs(self):
        for path in ("dev/go_failure_index.py","internal/note.md"):
            self.git("checkout","--detach",self.base)
            head=self.change(path)
            route=ci.routes(self.root,head,"pull_request",self.base)
            self.assertEqual(route["scope"],"FULL")
            self.assertFalse(route["conditional_native_scope"])
        self.git("checkout","--detach",self.base)
        self.git("update-index","--chmod=+x","README.md")
        self.git("commit","-qm","mode change")
        route=ci.routes(self.root,self.git("rev-parse","HEAD"),"pull_request",self.base)
        self.assertEqual(route["scope"],"FULL")
        self.assertFalse(route["conditional_native_scope"])

    def test_diverged_base_cannot_select_independent_scope(self):
        head=self.change("dev/doc_audit.py")
        self.git("checkout","--detach",self.base)
        base=self.change("README.md")
        route=ci.routes(self.root,head,"pull_request",base)
        self.assertEqual(route["scope"],"FULL")
        self.assertFalse(route["conditional_native_scope"])

    def test_version_delta_scope_is_conditional_not_native_pass(self):
        source=self.change("VERSION")
        route=ci.routes(self.root,source,"pull_request",self.base)
        self.assertTrue(route["conditional_native_scope"])
        jobs=ci.expected_jobs(ci.DAG,route,"pull_request",True)
        self.assertEqual(jobs["release-version-scope"],"OPTIONAL")
        self.assertEqual(jobs["s2-native-blackbox"],"CONDITIONAL")
        self.assertEqual(sum(v=="REQUIRED" for v in jobs.values()),0)
        quality=ci.expected_jobs(ci.QUALITY,route,"pull_request",True)
        self.assertEqual(quality["quality-gate"],"REQUIRED")
        self.assertEqual(quality["distribution / v1-source-quality-release-tooling"],"REQUIRED")
        self.assertEqual(quality["distribution-build / v1-linux-amd64-cgobuild"],"CONDITIONAL")
        self.assertEqual(quality["distribution / v1-exact-source-two-arch-manifest"],"CONDITIONAL")

    def test_stable_push_build_scope_is_conditional_not_acceptance(self):
        self.change("scripts/ci_change_scope.py")
        (self.root/"scripts/ci_change_scope.py").write_text(
            (ROOT/"scripts/ci_change_scope.py").read_text())
        self.git("add",".");self.git("commit","-qm","selector")
        base=self.git("rev-parse","HEAD")
        version=self.change("VERSION")
        r=ci.routes(self.root,version,"push",base,ref="v1")
        self.assertTrue(r["conditional_distribution_build"])
        jobs=ci.expected_jobs(ci.QUALITY,r,"push",True)
        self.assertEqual(jobs["quality-gate"],"REQUIRED")
        self.assertEqual(jobs["distribution / v1-source-quality-release-tooling"],"REQUIRED")
        self.assertEqual(jobs["distribution-build / v1-linux-amd64-cgobuild"],"CONDITIONAL")
        source=self.change("internal/control/tool.go")
        self.assertFalse(ci.routes(self.root,source,"push",base,ref="v1")["conditional_distribution_build"])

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
