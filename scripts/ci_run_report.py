"""Read-only exact-run and job census, for Box, local Git and CI.

Historical snapshots are advisory; reported success is not acceptance.
No dispatch, cancellation, rerun, write or credential discovery.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import ci_read_metrics as metrics
import ci_native_perf as native_perf
from release_plan import Github, counted_pages, load_json
from release_candidate import REPO_ID
from release_version_plan import SHA

REPO = "vanishs/boxweave"
ROOT = Path(__file__).resolve().parents[1]
QUALITY = ".github/workflows/quality-gate.yml"
DAG = ".github/workflows/v1-s2-native.yml"
N2 = ".github/workflows/v1-n2-installed-lifecycle.yml"
S25 = ".github/workflows/v1-pr191-s25-scoped.yml"
S1 = ".github/workflows/v1-s1-check.yml"
DIST = ".github/workflows/v1-release.yml"
FORWARD = ".github/workflows/v1-forward-install-policy.yml"
SCHEMA = ".github/workflows/v1-schema-evolution-installed.yml"
UNIFIED = ".github/workflows/v1-release-orchestration.yml"
WORKFLOW_PATH = re.compile(r"\.github/workflows/[a-zA-Z0-9_.-]+\.ya?ml")
EVENTS = {"pull_request", "push", "workflow_dispatch", "issue_comment"}
PENDING = {"queued", "in_progress", "waiting", "requested", "pending"}
FAILED = {"failure", "timed_out", "action_required", "startup_failure"}
SAFE_NAME = re.compile(r"[^\x00-\x1f\x7f]{1,200}")
MAX_RUNS = 20
MAX_ATTEMPTS = 10


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positive(value):
    return type(value) is int and 0 < value < 10**20


def stamp(value):
    if value is None:
        return None
    require(isinstance(value,str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)",value), "invalid timing metadata")
    result=datetime.fromisoformat(value.replace("Z","+00:00"))
    require(result.tzinfo is not None,"naive timing metadata")
    return result.astimezone(timezone.utc)


def seconds(start,end):
    if start is None or end is None:
        return None
    require(end>=start,"negative timing interval")
    return round((end-start).total_seconds(),3)


def state(row):
    status,conclusion=row.get("status"),row.get("conclusion")
    if status in PENDING and conclusion is None:
        return "PENDING"
    if status!="completed":
        return "REVIEW_REQUIRED"
    if conclusion=="success":
        return "REPORTED_SUCCESS"
    if conclusion in FAILED:
        return "FAIL"
    if conclusion=="cancelled":
        return "CANCELLED"
    if conclusion=="skipped":
        return "SKIPPED"
    return "REVIEW_REQUIRED"


def path_of(run):
    path=run.get("path","").split("@",1)[0]
    require(WORKFLOW_PATH.fullmatch(path),"invalid workflow path")
    return path


def association(run, pr, base, source):
    if run["event"]!="pull_request":
        return "NOT_PR"
    links=run.get("pull_requests",[])
    require(isinstance(links,list),"invalid PR association")
    matches=[p for p in links if isinstance(p,dict) and p.get("number")==pr
             and p.get("base",{}).get("ref")=="v1"
             and p.get("base",{}).get("repo",{}).get("id")==REPO_ID
             and p.get("head",{}).get("repo",{}).get("id")==REPO_ID]
    if len(matches)!=1:
        return "UNVERIFIED"
    link=matches[0]
    if link["head"].get("sha")!=source:
        return "LIVE_HEAD_CHANGED"
    if link["base"].get("sha")!=base:
        return "LIVE_BASE_CHANGED"
    return "EXACT_CURRENT_ASSOCIATION"


def run_identity(run,source,event):
    require(isinstance(run,dict) and positive(run.get("id")) and positive(run.get("run_attempt"))
            and run["run_attempt"]<=MAX_ATTEMPTS and run.get("head_sha")==source
            and run.get("event")==event
            and run.get("repository",{}).get("id")==REPO_ID
            and run.get("repository",{}).get("full_name")==REPO
            and positive(run.get("head_repository",{}).get("id"))
            and (run["head_repository"]["id"]!=REPO_ID or run["head_repository"].get("full_name")==REPO),
            "wrong or unsupported exact run identity")
    path_of(run)


def census(api,path,key):
    sep="&" if "?" in path else "?"
    return counted_pages(lambda page:api.request(path+(sep+"page="+str(page) if page>1 else "")),key)


def pr_observation(row, number):
    """Keep only exact, sanitized current PR identity, never mutable run proof."""
    require(isinstance(row,dict) and positive(number) and row.get("number")==number
            and row.get("state") in ("open","closed"), "invalid current PR observation")
    head,base=row.get("head",{}),row.get("base",{})
    require(isinstance(head,dict) and isinstance(base,dict)
            and base.get("ref")=="v1" and base.get("repo",{}).get("id")==REPO_ID
            and base["repo"].get("full_name")==REPO
            and all(isinstance(x.get("sha"),str) and SHA.fullmatch(x["sha"]) for x in (head,base))
            and positive(head.get("repo",{}).get("id")), "wrong current PR identity")
    return {"number":number,"state":row["state"],"head":head["sha"],"base":base["sha"],
            "head_repository_id":head["repo"]["id"]}


def relevance(observation,pr,source,base):
    if observation is None:
        return "CURRENT_PR_NOT_OBSERVED"
    require(isinstance(observation,dict)
            and set(observation)=={"number","state","head","base","head_repository_id"}
            and positive(observation["number"]) and observation["number"]==pr
            and observation["state"] in ("open","closed")
            and positive(observation["head_repository_id"])
            and all(isinstance(observation[x],str) and SHA.fullmatch(observation[x])
                    for x in ("head","base")), "invalid sanitized current PR")
    if observation["head_repository_id"]!=REPO_ID:
        return "FOREIGN_PR_UNVERIFIED"
    if observation["head"]!=source:
        return "SUPERSEDED_HEAD"
    if observation["base"]!=base:
        return "STALE_BASE"
    if observation["state"]!="open":
        return "PR_CLOSED"
    return "CURRENT_HEAD_BASE_OBSERVED"


def capture(api,source,event,run_id=None,*,pr=None):
    require(SHA.fullmatch(source) and event in EVENTS,"invalid exact source/event")
    if run_id is not None:
        require(positive(run_id),"invalid run ID")
        runs=[api.request("actions/runs/"+str(run_id))]
        require(runs[0].get("id")==run_id,"explicit run ID mismatch")
        origin="EXPLICIT_RUN"
    else:
        runs=census(api,"actions/runs?head_sha="+source+"&event="+event+"&per_page=100","workflow_runs")
        origin="EXACT_HEAD_RUN_CENSUS"
    require(len(runs)<=MAX_RUNS,"too many runs; inspect one explicit run")
    output=[]
    for listed in runs:
        run_identity(listed,source,event)
        prefix="actions/runs/"+str(listed["id"])
        # The exact counted list row (or explicit GET) is already an
        # initial observation. Re-observe after collecting every attempt;
        # no redundant initial detail GET, and no cross-invocation cache.
        run=listed
        attempts=[]
        for n in range(1,run["run_attempt"]+1):
            rows=census(api,prefix+"/attempts/"+str(n)+"/jobs?per_page=100","jobs")
            attempts.append({"attempt":n,"total_count":len(rows),"jobs":rows})
        final=api.request(prefix)
        run_identity(final,source,event)
        fields=("id","run_attempt","head_sha","event","workflow_id","status","conclusion",
                "head_branch","repository","head_repository","pull_requests")
        require(path_of(final)==path_of(run) and all(final.get(k)==run.get(k) for k in fields),
                "run changed during capture; take another snapshot")
        output.append({"run":run,"attempts":attempts})
    result={"format":1,"repository":REPO,"source":source,"event":event,"inventory":origin,
            "total_count":len(output),"runs":output}
    if pr is not None:
        require(event=="pull_request" and positive(pr),"invalid current PR request")
        result["current_pr"]=pr_observation(api.request("pulls/"+str(pr)),pr)
    return result


def git_at(root,source,path):
    return subprocess.check_output(["git","-C",str(root),"show",source+":"+path],
                                   stderr=subprocess.DEVNULL,text=True,timeout=15)


def routes(root,source,event,base=None,ref=None):
    """Read actual committed route, never the dirty worktree.
    Unknown diff or source is explicit, not an invented required lane set.
    """
    require(SHA.fullmatch(source) and event in EVENTS,"invalid route source")
    require(subprocess.check_output(["git","-C",str(root),"rev-parse",source+"^{commit}"],
                                    stderr=subprocess.DEVNULL,text=True,timeout=15).strip()==source,
            "exact route commit unavailable")
    q=git_at(root,source,QUALITY)
    combined="uses: ./.github/workflows/v1-release.yml" in q and "uses: ./.github/workflows/v1-s1-check.yml" in q
    parallel_distribution=combined and "\n  distribution-build:\n" in q and "phase: finalize" in q
    n=git_at(root,source,DAG)
    critical_native="needs: [release-version-scope, n2-critical, n2-mapped, s25]" in n
    scoped_native=critical_native or "needs: [release-version-scope, n2-mapped, s25]" in n
    dag="needs: [n2-mapped, s25]" in n or scoped_native
    expected={}
    native_jobs={}
    if dag:
        # Derive the partition from the selected commit, not current manifests.
        names=("n2-critical","n2-mapped","n2-independent") if critical_native else ("n2-mapped","n2-independent")
        groups={}
        for name in names:
            sections=re.findall(r"^  "+name+r":\n((?:^(?:    .*|)$\n)*)",n,re.M)
            require(len(sections)==1,"unrecognized committed native producer")
            definitions=re.findall(r"^      modes: '(\[.*\])'$",sections[0],re.M)
            require(len(definitions)==1,"unrecognized committed native partition")
            groups[name]=json.loads(definitions[0])
        members=[m for g in groups.values() for m in g]
        require(all(isinstance(g,list) and g and all(isinstance(m,str) and re.fullmatch(r"scoped(?:-[a-z0-9-]+)?",m) for m in g) for g in groups.values())
                and len(set(members))==len(members),"unrecognized committed native partition")
        native_jobs={name+" / installed-lifecycle ("+m+")":"REQUIRED"
                     for name,group in groups.items() for m in group}
        native_jobs.update({"s25 / s25-scoped-nested-startup-and-lifecycle":"REQUIRED",
                            "s2-native-blackbox":"REQUIRED"})
        if "\n  native-build:\n" in n:
            native_jobs["native-build"]="OPTIONAL"
        if scoped_native:
            native_jobs["release-version-scope"]="OPTIONAL"
    scope="UNKNOWN"
    exact_impact="CI_INDEPENDENT_PYTHON=PASS" in q
    rows=None
    conditional_native_scope=False
    specialty_scope={}
    specialty_jobs={}
    conditional_distribution_build=False
    if event=="pull_request":
        expected[QUALITY]="REQUIRED"
        if base:
            require(SHA.fullmatch(base),"invalid route base")
            try:
                merge=subprocess.check_output(["git","-C",str(root),"merge-base",base,source],
                                              stderr=subprocess.DEVNULL,text=True,timeout=15).strip()
                paths=subprocess.check_output(["git","-C",str(root),"diff","--name-only","--no-renames","-z",merge,source,"--"],timeout=15)
                paths=[p.decode("utf-8") for p in paths.split(b"\0") if p]
                from ci_change_scope import docs_only, independent_python_delta, native_text_doc, regular_pr_delta
                if exact_impact:
                    # The current classifier requires the supplied exact
                    # event base to be the unique ancestor and regular
                    # modes, not just an extension from a merge-base diff.
                    ancestors=subprocess.check_output(["git","-C",str(root),"merge-base","--all",base,source],
                                                      stderr=subprocess.DEVNULL,text=True,timeout=15).split()
                    scope="FULL"
                    if ancestors==[base]:
                        raw=subprocess.check_output(["git","-C",str(root),"diff","--raw","--no-abbrev",
                                                     "--no-renames","--no-ext-diff","-z",base,source,"--"],timeout=15)
                        try:
                            rows=regular_pr_delta(raw)
                        except ValueError:
                            rows=None
                        if rows and all(native_text_doc(p) for p,_ in rows):
                            scope="DOCS_ONLY"
                        elif rows and independent_python_delta(rows):
                            scope="INDEPENDENT_CONDITIONAL"
                else:
                    scope="DOCS_ONLY" if docs_only(paths) else "FULL"
            except (subprocess.SubprocessError,OSError,UnicodeError):
                paths=None
                rows=None
        else:
            paths=None
        # The exact event and journal proof are runtime inputs. A VERSION
        # delta alone cannot prove deferral; report conditional, not PASS.
        conditional_native_scope=scoped_native and (paths is None or paths==["VERSION"])
        if "--native" in n and "Verify complete exact-head development native impact" in n:
            # The runtime event, mode, base and forced-full override may refuse
            # an otherwise eligible path set. Never infer a native PASS.
            from ci_change_scope import NATIVE_OFFLINE_RELEASE, native_text_doc, independent_python_path
            if exact_impact:
                conditional_native_scope = conditional_native_scope or bool(rows and all(
                    native_text_doc(p) or (status=="M" and p in NATIVE_OFFLINE_RELEASE) or
                    (scope=="INDEPENDENT_CONDITIONAL" and status=="M" and independent_python_path(p))
                    for p,status in rows))
            else:
                conditional_native_scope = conditional_native_scope or bool(paths and all(
                    native_text_doc(p) or p in NATIVE_OFFLINE_RELEASE for p in paths))
        conditional_distribution_build="prebuilt-build:" in q and (paths is None or paths==["VERSION"])
        if not combined:
            expected[S1]=expected[DIST]="CONDITIONAL_SCOPE"
        # Match the exact checked-in positive path filters. Unsupported
        # glob syntax remains unknown instead of a false no-run expectation.
        def path_route(path):
            from fnmatch import fnmatchcase
            try:
                text=git_at(root,source,path)
            except subprocess.CalledProcessError:
                return "NOT_TRIGGERED"
            trigger=text.split("  pull_request:",1)
            if len(trigger)!=2:
                return "NOT_TRIGGERED"
            block=trigger[1].split("\n  workflow_dispatch:",1)[0].split("\npermissions:",1)[0]
            patterns=[line.strip()[2:].strip(chr(39)+chr(34)) for line in block.splitlines() if line.startswith("      - ")]
            if "    paths:" not in block:
                return "EXPECTED"
            if paths is None or not patterns or any(x.startswith("!") or "[" in x or "?" in x for x in patterns):
                return "CONDITIONAL_PATH"
            return "EXPECTED" if any(fnmatchcase(p,g) for p in paths for g in patterns) else "NOT_TRIGGERED"
        expected[DAG if dag else N2]=path_route(DAG if dag else N2)
        if not dag:
            expected[S25]=path_route(S25)
            expected[DAG]=path_route(DAG)
        expected[FORWARD]=path_route(FORWARD)
        for specialty in (FORWARD,SCHEMA):
            try:
                wf=git_at(root,source,specialty)
            except subprocess.CalledProcessError:
                continue
            if "  impact-scope:" in wf:
                from ci_change_scope import SPECIALTY_RELEASE_ONLY, native_text_doc, independent_python_path
                eligible = (bool(rows and all(native_text_doc(p) or
                            (status=="M" and (p in SPECIALTY_RELEASE_ONLY or
                             (scope=="INDEPENDENT_CONDITIONAL" and independent_python_path(p))))
                            for p,status in rows)) if exact_impact else
                            bool(paths and all(native_text_doc(p) or p in SPECIALTY_RELEASE_ONLY for p in paths)))
                specialty_scope[specialty]=bool(paths is None or paths==["VERSION"] or eligible)
                # The slim Layout v2 lanes have a distinct committed inventory.
                # Retain historical report behavior when inspecting older runs.
                if specialty==FORWARD and re.search(r"^        mode: \[fresh\]$",wf,re.M):
                    specialty_jobs[specialty]=["install-policy (fresh)"]
                elif specialty==SCHEMA and "        source: ['fresh-v10']" in wf:
                    specialty_jobs[specialty]=["baseline (fresh-v10)"]
                elif specialty==FORWARD and re.search(r"^        mode: \[fresh, legacy-unset, legacy-exact\]$",wf,re.M):
                    specialty_jobs[specialty]=["install-policy ("+m+")" for m in
                                               ("fresh","legacy-unset","legacy-exact")]
                elif (specialty==SCHEMA and "        source: ['fresh-v9']" in wf
                      and not re.search(r"^  upgrade_[0-9]+:",wf,re.M)):
                    specialty_jobs[specialty]=["baseline (fresh-v9)"]
                expected[specialty]=path_route(specialty)
    elif event=="push":
        if ref=="v1":
            scope="FULL";expected[QUALITY]="EXPECTED"
            # A VERSION delta alone is not an authorized Stable merge. The
            # original runtime event and journal may defer RC.1 only.
            try:
                selector=git_at(root,source,"scripts/ci_change_scope.py")
                if "def stable_version_preparation_push(" in selector and "prebuilt-build:" in q:
                    if base is None:
                        conditional_distribution_build=True
                    else:
                        require(SHA.fullmatch(base),"invalid route base")
                        delta=subprocess.check_output(["git","-C",str(root),"diff","--name-only","--no-renames","-z",base,source,"--"],timeout=15)
                        conditional_distribution_build=delta==b"VERSION\0"
            except (subprocess.SubprocessError,OSError,UnicodeError):
                pass
            if not combined: expected[DIST]="EXPECTED"
        elif ref and re.fullmatch(r"release/v1\.\d+\.\d+-rc\.[1-9]\d*",ref):
            scope="FULL";expected[DIST]=expected[N2]="EXPECTED"
        elif ref=="feat/v1-s1-foundation-20261108" or (ref and ref.startswith("feat/v1-") and '"feat/v1-*"' in q):
            expected[QUALITY]="EXPECTED"
            if not combined: expected[DIST]="EXPECTED"
    elif event=="workflow_dispatch":
        # Explicit manual workflows have different input/authorization paths.
        # Never infer that a release request requires a fresh build.
        scope="MANUAL_CONDITIONAL"
    return {"scope":scope,"combined":combined,"parallel_distribution":parallel_distribution,"native_dag":dag,"native_jobs":native_jobs,"conditional_native_scope":conditional_native_scope,"specialty_scope":specialty_scope,"specialty_jobs":specialty_jobs,"conditional_distribution_build":conditional_distribution_build,"ref":ref,"expected_workflows":expected,
            "runtime_scope_conditional":exact_impact and event=="pull_request" and scope=="DOCS_ONLY",
            "note":"Path expectations are advisory; GitHub event identity, file modes, fork, overrides and workflow inputs may affect scheduling."}


def observed_dependencies(path, route, name, names):
    """Reviewed route model, not a scheduler event or a universal YAML parser.

    Only known first-attempt Quality/native graphs are described here.
    Missing/unknown route information must not imply zero dependencies.
    """
    if path == DAG and route.get("native_dag") and route.get("native_jobs"):
        scope=["release-version-scope"] if "release-version-scope" in route["native_jobs"] else []
        if name=="release-version-scope":
            return []
        if name in ("native-build", "s25 / s25-scoped-nested-startup-and-lifecycle"):
            return scope
        if name.startswith("n2-critical / installed-lifecycle ("):
            if name in route["native_jobs"]:
                return scope
        if name.startswith(("n2-mapped / installed-lifecycle (", "n2-independent / installed-lifecycle (")):
            if name in route["native_jobs"]:
                return scope+(["native-build"] if "native-build" in route["native_jobs"] else [])
        if name == "s2-native-blackbox":
            return scope+sorted(n for n in route["native_jobs"] if n.startswith(("n2-critical / ", "n2-mapped / "))) + [
                "s25 / s25-scoped-nested-startup-and-lifecycle"]
    if path == QUALITY and route.get("combined"):
        parallel=route.get("parallel_distribution")
        scope="v1-candidate-change-scope"
        source="v1-source-quality-release-tooling"
        matrix=["v1-linux-amd64-cgobuild","v1-linux-arm64-cgobuild"]
        if name=="quality-gate":
            return []
        if name=="source-s1 / build-test":
            return ["quality-gate"]
        if parallel and name.startswith("distribution-build / "):
            child=name.split(" / ",1)[1]
            prefix="distribution-build / "
            if child==scope:
                return []
            if child in matrix:
                return [prefix+scope]
            if child=="v1-candidate-prebuild-verdict":
                skipped=prefix+"v1-linux-${{ matrix.goarch }}-cgobuild"
                return [prefix+scope]+([skipped] if skipped in names else [prefix+x for x in matrix])
        if name.startswith("distribution / "):
            child=name.split(" / ",1)[1]
            prefix="distribution / "
            if child==scope:
                return ["quality-gate"]+(["distribution-build / v1-candidate-prebuild-verdict"] if parallel else [])
            if child==source or (not parallel and child in matrix):
                return [prefix+scope]
            if child=="v1-exact-source-two-arch-manifest":
                return [prefix+scope,prefix+source]+([] if parallel else [prefix+x for x in matrix])
    return None


def timing_observations(run, history, route):
    """Disjoint observed intervals; queue and approval duration stay unknown.

    A dependency completion timestamp is a modeled lower bound on readiness.
    GitHub job creation can occur before or after dependencies settle. A
    created-to-start interval is retained independently, never added to it.
    """
    path=path_of(run)
    names={j["name"]:j for j in history if j["attempt"]==1}
    run_created=stamp(run.get("created_at"))
    for row in history:
        timing={"dependency_state":"UNKNOWN_ROUTE","dependency_job_ids":[],
                "dependency_completed_at":None,"dependency_to_start_s":None,
                "run_created_to_dependency_s":None,
                "run_created_to_start_s":None,
                "runner_queue_s":None,"approval_wait_s":None}
        row["timing"]=timing
        started=stamp(row["started_at"])
        if row["state"]=="SKIPPED":
            timing["dependency_state"]="NOT_EXECUTED"
            continue
        # Partial reruns can use retained dependencies or earlier attempts;
        # do not claim timing from an inferred cross-attempt graph.
        if row["attempt"]!=1 or run["run_attempt"]!=1:
            timing["dependency_state"]="RERUN_UNKNOWN"
            continue
        if started and run_created and started>=run_created:
            timing["run_created_to_start_s"]=seconds(run_created,started)
        deps=observed_dependencies(path,route,row["name"],names)
        if deps is None:
            continue
        if not deps:
            timing["dependency_state"]="ROOT_NO_JOB_DEPENDENCIES"
            continue
        resolved=[names.get(d) for d in deps]
        if any(d is None or d["state"] not in ("REPORTED_SUCCESS","SKIPPED","FAIL","CANCELLED")
               or not d["completed_at"] for d in resolved):
            timing["dependency_state"]="INCOMPLETE_DEPENDENCIES"
            continue
        # Skipped jobs have scheduler completion but no execution interval.
        # Failed optional dependencies can still settle; not a PASS witness.
        completed=max(stamp(d["completed_at"]) for d in resolved)
        timing["dependency_job_ids"]=[d["id"] for d in resolved]
        timing["dependency_completed_at"]=completed.isoformat()
        if started and completed>started:
            timing["dependency_state"]="TIMESTAMP_CONTRADICTION"
            continue
        timing["dependency_state"]="MODELED_FROM_OBSERVED_COMPLETIONS"
        timing["dependency_to_start_s"]=seconds(completed,started)
        if run_created and completed>=run_created:
            timing["run_created_to_dependency_s"]=seconds(run_created,completed)


def execution_window(history):
    # Use actual completed executions only, not skipped timestamps, aliases,
    # run.updated_at or a guessed workflow/approval duration.
    rows=[j for j in history if j["execution_s"] is not None]
    spans=sorted((stamp(j["started_at"]),stamp(j["completed_at"])) for j in rows)
    if not spans:
        return {"first_execution_to_last_completion_s":None,"execution_union_s":None,
                "max_concurrent_completed_jobs":None}
    merged=[]
    events=[]
    for a,b in spans:
        if a<b:
            events.extend(((a,1),(b,-1)))
        if merged and a<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:
            merged.append((a,b))
    active=peak=0
    for _,delta in sorted(events):
        active+=delta
        peak=max(peak,active)
    return {"first_execution_to_last_completion_s":seconds(spans[0][0],max(b for _,b in spans)),
            "execution_union_s":sum(seconds(a,b) for a,b in merged),
            "max_concurrent_completed_jobs":peak}



def safe_name(value):
    require(isinstance(value,str) and SAFE_NAME.fullmatch(value),"invalid job or step name")
    return value


def jobs_for(entry,source,event):
    run=entry["run"]
    attempts=entry["attempts"]
    require(isinstance(attempts,list) and [a.get("attempt") for a in attempts]==list(range(1,run["run_attempt"]+1)),
            "incomplete attempt census")
    ids=set(); raw=[]; history=[]; latest={}
    for attempt in attempts:
        rows=attempt["jobs"]
        require(isinstance(rows,list) and type(attempt["total_count"]) is int
                and attempt["total_count"]==len(rows),"incomplete job census")
        names=set()
        for job in rows:
            jid=job.get("id");name=safe_name(job.get("name"))
            require(positive(jid) and jid not in ids and name not in names and job.get("run_id")==run["id"]
                    and job.get("run_attempt")==attempt["attempt"] and job.get("head_sha")==source,
                    "duplicate or foreign original job")
            ids.add(jid);names.add(name)
            raw.append(job)
    from ci_job_history import original_jobs
    originals,aliases=original_jobs(raw)
    for job in originals:
        jid=job["id"];name=job["name"]
        start,end,created=map(stamp,(job.get("started_at"),job.get("completed_at"),job.get("created_at")))
        status=state(job)
        # Skipped jobs have no actual execution even if timestamps exist.
        duration=seconds(start,end) if status!="SKIPPED" and job["status"]=="completed" else None
        steps=[];step_ids=set()
        for s in job.get("steps",[]):
            number=s.get("number")
            require(positive(number) and number not in step_ids,"duplicate or invalid step number")
            step_ids.add(number)
            steps.append({"number":number,"name":safe_name(s.get("name")),"state":state(s),
                          "elapsed_s":seconds(stamp(s.get("started_at")),stamp(s.get("completed_at")))
                          if s.get("status")=="completed" and s.get("conclusion")!="skipped" else None})
        row={"id":jid,"name":name,"attempt":job["run_attempt"],"state":status,
             "created_at":created.isoformat() if created else None,
             "started_at":start.isoformat() if start else None,
             "completed_at":end.isoformat() if end else None,
             "execution_s":duration,"created_to_start_s":seconds(created,start) if status!="SKIPPED" else None,
             "steps":steps,"url":f"https://github.com/{REPO}/actions/runs/{run['id']}/job/{jid}"}
        history.append(row)
        latest[name]=row
    return history,latest,aliases


SOURCE_GROUPS={"format","yaml","shell","vet","model","race"}
ARCH_REASON={"FORCED_SCOPE","SOURCE_CONTEXT","INPUTS","CHECKOUT_RECIPE","RUNNER_ENVIRONMENT",
             "TOOL_ENVIRONMENT","TARGET_ENVIRONMENT","ORIGINAL_PROOF","ORIGINAL_READ_UNAVAILABLE",
             "RECORD_INPUTS_MISSING","INPUTS_CHANGED","RECEIPT_WRITE"}
ARCH_JOB=re.compile(r"(?:distribution(?:-build)? / )?v1-linux-(amd64|arm64)-cgobuild")
ARCH_TEST="Full architecture Go regression"
ARCH_BUILD="Verify native target, source version, CGO and build exact candidate"


def source_build_observations(raw):
    """Fixed literal output only; the records are not adoption authority."""
    result={}
    groups={}
    def add(key,value):
        require(key not in result,"duplicate source/build observation")
        result[key]=value
    for original in raw.splitlines():
        line=native_perf.STAMP.sub("",native_perf.ANSI.sub("",original))
        m=re.fullmatch(r"STATIC_SOURCE_CHECK (format|yaml|shell|vet|model|race) (REUSED|EXECUTE)",line)
        if m:
            require(m[1] not in groups,"duplicate source group observation")
            groups[m[1]]=m[2]
            continue
        m=re.fullmatch(r"CI_ARCHITECTURE_REGRESSION=(EXECUTE|REUSED) arch=(amd64|arm64) elapsed_s=([0-9]{1,6}(?:\.[0-9]{1,6})?)",line)
        if m:
            add("architecture",{"mode":m[1],"arch":m[2],"prepare_s":float(m[3])})
            continue
        m=re.fullmatch(r"CI_ARCHITECTURE_ORIGINAL_RETAINED=(true|false)",line)
        if m:
            add("retained",m[1]=="true")
            continue
        m=re.fullmatch(r"CI_ARCHITECTURE_(FALLBACK|RECORD_REFUSED)=([A-Z_]+)",line)
        if m:
            add(m[1].lower(),m[2])
            continue
        m=re.fullmatch(r"CI_CANDIDATE_(COMPILE|LICENSE_SMOKE)_SECONDS=([0-9]{1,6}(?:\.[0-9]{1,6})?)",line)
        if m:
            add(m[1].lower()+"_s",float(m[2]))
    if groups:
        result["static_groups"]=groups
    return validate_source_build(result)


def validate_source_build(value):
    require(isinstance(value,dict) and set(value)<={"architecture","retained","fallback","record_refused",
            "compile_s","license_smoke_s","static_groups"},"invalid source/build observations")
    def duration(x):
        return type(x) in (int,float) and 0<=x<=86400
    if "architecture" in value:
        a=value["architecture"]
        require(isinstance(a,dict) and set(a)=={"mode","arch","prepare_s"}
                and a["mode"] in ("EXECUTE","REUSED") and a["arch"] in ("amd64","arm64")
                and duration(a["prepare_s"]),"invalid architecture observation")
    if "retained" in value:
        require(type(value["retained"]) is bool,"invalid original retention observation")
    for key in ("fallback","record_refused"):
        if key in value:
            require(isinstance(value[key],str) and value[key] in ARCH_REASON,"invalid architecture reason")
    for key in ("compile_s","license_smoke_s"):
        if key in value:
            require(duration(value[key]),"invalid candidate timing")
    if "static_groups" in value:
        groups=value["static_groups"]
        require(isinstance(groups,dict) and set(groups)<=SOURCE_GROUPS
                and all(x in ("EXECUTE","REUSED") for x in groups.values()),"invalid source group observation")
    return value


def expected_jobs(path,route,event,same_repo):
    scope=route.get("scope","UNKNOWN")
    if path==QUALITY:
        jobs={"quality-gate":"REQUIRED"}
        if route.get("combined"):
            s1="REQUIRED" if (scope=="FULL" and event=="pull_request") or (event=="push" and route.get("ref")=="feat/v1-s1-foundation-20261108") else "SKIP_BY_SCOPE" if event=="push" and route.get("ref")=="v1" else "CONDITIONAL"
            if scope=="DOCS_ONLY":s1="CONDITIONAL" if route.get("runtime_scope_conditional") else "SKIP_BY_SCOPE"
            jobs["source-s1 / build-test"]=s1
            jobs["distribution / v1-candidate-change-scope"]="REQUIRED" if event in ("push","pull_request") else "CONDITIONAL"
            for name in ("v1-source-quality-release-tooling","v1-linux-amd64-cgobuild","v1-linux-arm64-cgobuild","v1-exact-source-two-arch-manifest"):
                jobs["distribution / "+name]=("CONDITIONAL" if route.get("runtime_scope_conditional") else
                                              "SKIP_BY_SCOPE" if scope=="DOCS_ONLY" else
                                              "REQUIRED" if scope=="FULL" else "CONDITIONAL")
            for name in ("v1-prerelease-native-S2-isolated-runner","v1-prerelease-nested-S2.5-isolated-runner"):
                jobs["distribution / "+name]="SKIP_BY_SCOPE"
            if route.get("parallel_distribution"):
                required="REQUIRED" if event in ("push","pull_request") else "CONDITIONAL"
                jobs["distribution-build / v1-candidate-change-scope"]=required
                jobs["distribution-build / v1-candidate-prebuild-verdict"]=required
                for name in ("v1-linux-amd64-cgobuild","v1-linux-arm64-cgobuild"):
                    jobs["distribution-build / "+name]=("CONDITIONAL" if route.get("conditional_distribution_build")
                                                         else jobs["distribution / "+name])
                    jobs["distribution / "+name]="SKIP_BY_SCOPE"
                if route.get("conditional_distribution_build"):
                    jobs["distribution / v1-exact-source-two-arch-manifest"]="CONDITIONAL"
                jobs["distribution / v1-candidate-prebuild-verdict"]="SKIP_BY_SCOPE"
                for name in ("v1-source-quality-release-tooling","v1-exact-source-two-arch-manifest",
                             "v1-prerelease-native-S2-isolated-runner","v1-prerelease-nested-S2.5-isolated-runner"):
                    jobs["distribution-build / "+name]="SKIP_BY_SCOPE"
        return jobs
    if path==DAG and route.get("native_dag") and event=="pull_request":
        return {name: ("OPTIONAL" if need=="OPTIONAL" else
                       "SKIP_BY_SCOPE" if not same_repo else
                       "CONDITIONAL" if route.get("conditional_native_scope") else need)
                for name,need in route.get("native_jobs",{}).items()}
    if path in (FORWARD,SCHEMA) and event=="pull_request" and path in route.get("specialty_scope",{}):
        state="SKIP_BY_SCOPE" if not same_repo else "CONDITIONAL" if route["specialty_scope"][path] else "REQUIRED"
        jobs={"impact-scope":"REQUIRED" if same_repo else "SKIP_BY_SCOPE"}
        if path in route.get("specialty_jobs",{}):
            jobs.update(dict.fromkeys(route["specialty_jobs"][path],state))
        elif path==FORWARD:
            jobs.update({"install-policy ("+m+")":state for m in
                         ("fresh","compression-upgrade","interception-upgrade","legacy-unset","legacy-exact")})
        else:
            jobs.update({name:state for name in ("upgrade_120","upgrade_110","upgrade_100",
                        "baseline (1.3.2)","baseline (fresh-v8)","baseline (fresh-v9)","demo")})
        return jobs
    if path==FORWARD and event=="pull_request":
        return {"install-policy ("+m+")":"REQUIRED" if same_repo else "SKIP_BY_SCOPE" for m in ("fresh","legacy-unset","legacy-exact")}
    # Other historical, direct RC or Unified paths: report real jobs and
    # conditional skips; never invent an expected release transaction.
    return {}


def failure_hint(row):
    if row["state"]=="PENDING":
        return {"category":"PENDING_OR_ADMISSION","next":"Inspect original job status; no automatic rerun."}
    if row["state"] not in ("FAIL","CANCELLED"):
        return None
    failed=[s for s in row["steps"] if s["state"]=="FAIL"]
    first=failed[0]["name"] if failed else None
    low=(first or "").lower()
    # This is diagnostic navigation, not an acceptance verdict. Require
    # the exact deliberate final failure and the successful development
    # steps, never reinterpret an earlier genuine source failure.
    steps={step["name"]:step["state"] for step in row["steps"]}
    if (row["name"]=="quality-gate" and row["state"]=="FAIL"
            and len(failed)==1 and first=="Draft source feedback is not final acceptance"
            and steps.get("Full Go race regression tests")=="SKIPPED"
            and all(steps.get(name)=="REPORTED_SUCCESS" for name in (
                "Verify exact candidate source",
                "Determine verified lightweight vs full CI scope",
                "Complete offline Python regression (clean runner)",
                "Verify Go source builds"))):
        category="DRAFT_ACCEPTANCE_DEFERRED"
        next_step="Confirm the original DEFERRED_NOT_ACCEPTED marker; mark ready or use full rerun when final checks are needed. This failure is not a merge PASS."
    elif "crosswalk" in low or "evidence across" in low or "original" in low:
        category="ORIGINAL_EVIDENCE_OR_NATIVE_ASSERTION"
        next_step="Read exact original failed step; compare source, run, attempt and artifact identities. Do not replay effects."
    elif "python" in low:
        category="SOURCE_REGRESSION";next_step="Read failed unittest name; run the corresponding focused Python test."
    elif "race" in low or "go vet" in low:
        category="GO_REGRESSION";next_step="Read the first Go failure; use dev/go_failure_index.py or a focused go test."
    elif "native" in low or "installed" in low:
        category="NATIVE_ASSERTION_OR_ENVIRONMENT";next_step="Read original phase/marker; use ci_native_modes.py describe for the exact lane."
    else:
        category="FAILED_STEP_UNCLASSIFIED";next_step="Inspect original log before selecting a reproducer."
    return {"category":category,"first_failed_step":first,"next":next_step}


def report(snapshot,source,event,*,pr=None,base=None,route=None,metric_records=None,provenance="CALLER_SNAPSHOT"):
    require(isinstance(snapshot,dict) and snapshot.get("format")==1
            and snapshot.get("repository")==REPO and snapshot.get("source")==source
            and SHA.fullmatch(source) and event in EVENTS and snapshot.get("event")==event
            and snapshot.get("inventory") in ("EXPLICIT_RUN","EXACT_HEAD_RUN_CENSUS")
            and isinstance(snapshot.get("runs"),list)
            and type(snapshot.get("total_count")) is int
            and snapshot["total_count"]==len(snapshot["runs"])<=MAX_RUNS,
            "incomplete or foreign snapshot")
    require((pr is None)==(base is None) and (pr is None or (positive(pr) and SHA.fullmatch(base))),
            "supply exact PR number and base together")
    route=route or {"scope":"UNKNOWN","expected_workflows":{}}
    current=snapshot.get("current_pr")
    if current is not None:
        require(event=="pull_request" and pr is not None,"unbound current PR observation")
    current_relevance=relevance(current,pr,source,base) if event=="pull_request" else "NOT_PR"
    seen=set();out=[];by_path={};execution_index={}
    for entry in snapshot["runs"]:
        run=entry["run"];run_identity(run,source,event)
        rid=run["id"];path=path_of(run)
        if event=="push" and route.get("ref"):
            require(run.get("head_branch")==route["ref"],"run ref mismatch")
        require(rid not in seen,"duplicate run identity");seen.add(rid)
        by_path.setdefault(path,[]).append(rid)
        history,latest,aliases=jobs_for(entry,source,event)
        timing_observations(run,history,route)
        for job in history:
            key=(rid,job["id"],job["attempt"])
            require(key not in execution_index,"duplicate original execution")
            execution_index[key]=job
        association_state=association(run,pr,base,source) if pr else ("PR_NOT_BOUND" if event=="pull_request" else "NOT_PR")
        expected=expected_jobs(path,route,event,run["head_repository"]["id"]==REPO_ID)
        for prefix in ("distribution / ","distribution-build / "):
            placeholder=prefix+"v1-linux-${{ matrix.goarch }}-cgobuild"
            if (placeholder in latest and latest[placeholder]["state"]=="SKIPPED"
                    and all(expected.get(prefix+"v1-linux-"+arch+"-cgobuild")=="SKIP_BY_SCOPE"
                            for arch in ("amd64","arm64"))):
                expected[placeholder]="SKIP_BY_SCOPE"
                for arch in ("amd64","arm64"):
                    individual=prefix+"v1-linux-"+arch+"-cgobuild"
                    if individual not in latest:
                        expected.pop(individual,None)
        rows=[]
        for name in sorted(set(latest)|set(expected)):
            need=expected.get(name,"CONDITIONAL")
            if name not in latest:
                observed={"name":name,"state":"MISSING","attempt":None}
                verdict=("PENDING_NOT_OBSERVED" if run["status"]!="completed" else "REVIEW_REQUIRED") if need=="REQUIRED" else "NOT_OBSERVED"
            else:
                observed=latest[name];verdict=observed["state"]
                if verdict=="SKIPPED":
                    verdict="SKIPPED_BY_SCOPE" if need in ("SKIP_BY_SCOPE","OPTIONAL") else ("REQUIRED_SKIPPED" if need=="REQUIRED" else "SKIPPED_CONDITIONAL_UNVERIFIED")
            item={**observed,"expectation":need,"verdict":verdict}
            hint=failure_hint(observed)
            if hint:item["diagnosis"]=hint
            rows.append(item)
        executed=[j for j in history if j["state"]!="SKIPPED"]
        times=[j["execution_s"] for j in executed if j["execution_s"] is not None]
        start=stamp(run.get("created_at"));end=stamp(run.get("updated_at")) if run["status"]=="completed" else None
        elapsed=seconds(start,end)
        costs={}
        for job in executed:
            if job["execution_s"] is not None:
                costs[job["state"]]=round(costs.get(job["state"],0)+job["execution_s"],3)
        out.append({"id":rid,"path":path,"attempt":run["run_attempt"],"state":state(run),"association":association_state,
                    "current_pr_relevance":current_relevance,"execution_s_by_state":costs,
                    "created_to_last_update_s":elapsed,"observed_execution_s":sum(times),
                    "observed_runner_minutes":round(sum(times)/60,3),"timed_jobs":len(times),
                    "untimed_jobs":len(executed)-len(times),
                    "execution_window":execution_window(history),
                    "jobs":rows,"original_executions":history,"retained_job_aliases":aliases,
                    "url":f"https://github.com/{REPO}/actions/runs/{rid}"})
    all_records=[]
    observed_jobs=set()
    if metric_records is not None:
        require(isinstance(metric_records,list),"invalid supplied job observations")
        for observation in metric_records:
            required={"run_id","job_id","attempt","records","stages","diagnosis"}
            require(isinstance(observation,dict) and required<=set(observation)<=required|{"native_build","source_build"},
                    "invalid supplied job observation")
            key=tuple(observation[k] for k in ("run_id","job_id","attempt"))
            require(all(positive(x) for x in key) and key in execution_index and key not in observed_jobs,
                    "foreign or duplicate job observation")
            observed_jobs.add(key)
            records=observation["records"]
            require(isinstance(records,list),"invalid invocation list")
            summary=metrics.summarize(records) if records else {"state":"NOT_OBSERVED"}
            stages=observation["stages"]
            require(isinstance(stages,list) and len(stages)<=1000 and
                    all(isinstance(x,dict) and set(x)=={"stage","elapsed_s"} and STAGE.fullmatch(x["stage"])
                        and type(x["elapsed_s"]) is int and 0<=x["elapsed_s"]<=86400 for x in stages),
                    "invalid sanitized stage observations")
            diagnosis=observation["diagnosis"]
            require(diagnosis is None or diagnosis in LOG_CATEGORIES,"invalid diagnostic category")
            native = native_perf.validate(observation.get("native_build", {}))
            source_build=validate_source_build(observation.get("source_build",{}))
            if "architecture" in source_build:
                job_arch=ARCH_JOB.fullmatch(execution_index[key]["name"])
                require(job_arch is not None and job_arch[1]==source_build["architecture"]["arch"],
                        "architecture observation belongs to another job")
            observation_fields = {"read_metrics": summary, "stage_timings": stages,
                                  "supplied_log_category": diagnosis, "native_build": native,
                                  "source_build":source_build}
            execution_index[key].update(observation_fields)
            for run in out:
                if run["id"]==key[0]:
                    for job in run["jobs"]:
                        if job.get("id")==key[1] and job.get("attempt")==key[2]:
                            job.update(observation_fields)
            all_records.extend(records)
    # A subset (explicit-run) cannot prove other workflow absence.
    checks=[]
    if snapshot["inventory"]=="EXACT_HEAD_RUN_CENSUS":
        for path,need in route.get("expected_workflows",{}).items():
            ids=by_path.get(path,[])
            verdict=("AMBIGUOUS" if len(ids)>1 else "OBSERVED" if ids else
                     "MISSING" if need in ("REQUIRED","EXPECTED") else "NOT_TRIGGERED_BY_SCOPE" if need=="NOT_TRIGGERED" else "CONDITIONAL_NOT_OBSERVED")
            checks.append({"path":path,"expectation":need,"state":verdict,"run_ids":ids})
    for run in out:
        executed=[j for j in run["original_executions"] if j["state"]!="SKIPPED"]
        metric_rows=[row for job in executed for row in job.get("read_metrics",{}).get("rows",[])]
        http_rows=[row for row in metric_rows if row["http_attempts_observed"]]
        signed_rows=[row for row in http_rows if row["auth"]=="signed-download"]
        run["log_coverage"]={"observed":sum("read_metrics" in j for j in executed),
                             "executions":len(executed),
                             "with_http_records":sum(any(r["http_attempts_observed"]
                                for r in j.get("read_metrics",{}).get("rows",[])) for j in executed)}
        # These are partial sums of supplied counters, not whole-run totals.
        def counter(rows,key):
            values=[r[key] for r in rows if key in r]
            return sum(values) if values else None
        run["supplied_read_totals"]={"http_attempts":counter(http_rows,"attempts"),
                                      "response_bytes":counter(http_rows,"bytes_received"),
                                      "signed_download_bytes":counter(signed_rows,"bytes_received"),
                                      "legacy_commands":counter(metric_rows,"commands")}
    return {"format":1,"scope":"ADVISORY_CI_DIAGNOSTICS","provenance":provenance,
            "source":source,"event":event,"pr":pr,"base":base,"current_pr":current,"route":route,
            "workflow_checks":checks,"runs":out,
            "metrics":metrics.summarize(all_records) if all_records else {"state":"NOT_OBSERVED"},
            "supplied_job_observation_count":len(observed_jobs),"original_execution_count":len(execution_index),
            "note":"Observed jobs/attempts only; durations are not billing or exact critical path. A live association change is historical evidence, never current-head acceptance. No release/merge authority."}


STAGE=re.compile(r"(?:N2|S25)_(?:APT_)?STAGE_END=[a-z][a-z0-9-]{0,60}")
LOG_CATEGORIES={"EXACT_SOURCE_OR_ASSOCIATION_DRIFT","RATE_LIMIT_OBSERVED","AUTHORIZATION_OR_READ_UNAVAILABLE",
                "NATIVE_CAPABILITY_REFUSAL","TIMEOUT_OBSERVED","UNCERTAIN_ORIGINAL_EFFECT",
                "NATIVE_DRAFT_NOT_RUN"}


def observe_log(raw,run_id,job_id,attempt):
    """Only recognized literal markers; never copy arbitrary log text."""
    require(all(positive(x) for x in (run_id,job_id,attempt)),"invalid supplied log identity")
    records=[];stages=[];diagnosis=None
    for line in raw.splitlines():
        if "CI_READ_METRICS=" in line:
            # The metric line may have a timestamp and ANSI reset suffix.
            body=line.split("CI_READ_METRICS=",1)[1].strip().removesuffix(chr(27)+"[0m")
            records.append(load_json(body))
        found=re.search(r"((?:N2|S25)_(?:APT_)?STAGE_END=[a-z][a-z0-9-]{0,60}) elapsed_s=([0-9]{1,6})(?:\s|$)",line)
        if found and int(found[2])<=86400:
            stages.append({"stage":found[1],"elapsed_s":int(found[2])})
        # Recognize the emitted scope result, not a shell command that
        # prints it. Supplied log categories remain advisory observations.
        if diagnosis is None and re.fullmatch(
                r"(?:[0-9T:.+-]+Z )?CI_NONRELEASE_NATIVE_SCOPE=DEFERRED_DRAFT_FINAL_ACCEPTANCE "
                r"\(actual native acceptance NOT_RUN here\)",line):
            diagnosis="NATIVE_DRAFT_NOT_RUN"
        for marker,category in (
            ("exact producer PR association head mismatch","EXACT_SOURCE_OR_ASSOCIATION_DRIFT"),
            ("checkout source mismatch","EXACT_SOURCE_OR_ASSOCIATION_DRIFT"),
            ("RATE_LIMITED","RATE_LIMIT_OBSERVED"),("RELEASE_API_LIMIT","RATE_LIMIT_OBSERVED"),
            ("HTTP 403","AUTHORIZATION_OR_READ_UNAVAILABLE"),("HTTP 401","AUTHORIZATION_OR_READ_UNAVAILABLE"),
            ("UNSAFE_NATIVE_TEST_HOST","NATIVE_CAPABILITY_REFUSAL"),
            ("The action has timed out","TIMEOUT_OBSERVED"),
            ("EFFECT_UNCERTAIN","UNCERTAIN_ORIGINAL_EFFECT")):
            if marker in line and diagnosis is None:
                diagnosis=category
    metrics.summarize(records)
    require(len(stages)<=1000 and len(records)<=10000,"oversized supplied observations")
    return {"run_id":run_id,"job_id":job_id,"attempt":attempt,"records":records,
            "stages":stages,"diagnosis":diagnosis,"native_build":native_perf.parse(raw),
            "source_build":source_build_observations(raw)}


def markdown_report(result):
    """Small optional advisory summary, no raw step names or logs."""
    def shown(value):
        return "unknown" if value is None else str(value)
    lines=["## CI diagnostic (advisory)","",
           "Exact source: "+result["source"],"Event: "+result["event"],"",
           "| Run | State | Attempt | Observed runner-minutes | Execution span (s) | Peak overlap | Logs |",
           "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in result["runs"]:
        window=r["execution_window"];coverage=r["log_coverage"]
        lines.append(f"| [{r['id']}]({r['url']}) | {r['state']} | {r['attempt']} | {r['observed_runner_minutes']} | "
                     f"{shown(window['first_execution_to_last_completion_s'])} | "
                     f"{shown(window['max_concurrent_completed_jobs'])} | {coverage['observed']}/{coverage['executions']} |")
    for r in result["runs"]:
        reads=r["supplied_read_totals"]
        if r.get("current_pr_relevance") in ("SUPERSEDED_HEAD","STALE_BASE","PR_CLOSED","FOREIGN_PR_UNVERIFIED"):
            lines.extend(["","Run "+str(r["id"])+": "+r["current_pr_relevance"]+
                          "; retain the original verdict and inspect current-head checks separately."])
        costs=r.get("execution_s_by_state",{})
        if costs:
            lines.extend(["","Run "+str(r["id"])+" observed execution seconds by original outcome: "+
                          "; ".join(k+" "+str(v) for k,v in sorted(costs.items()))+"."])
        if any(j.get("diagnosis",{}).get("category")=="DRAFT_ACCEPTANCE_DEFERRED"
               for j in r["jobs"]):
            lines.extend(["","Run "+str(r["id"])+": required quality verdict is non-success; "
                          "the observed draft feedback step indicates deferred final acceptance. Confirm original log."])
        if any(j.get("supplied_log_category")=="NATIVE_DRAFT_NOT_RUN" for j in r["jobs"]):
            lines.extend(["","Run "+str(r["id"])+": supplied scope log reports draft Native NOT_RUN; "
                          "inspect original applicable jobs before accepting."])
        lines.extend(["","Run "+str(r["id"])+" supplied log counters only: HTTP attempts "+
                      shown(reads["http_attempts"])+"; response bytes "+shown(reads["response_bytes"])+
                      "; signed download bytes "+shown(reads["signed_download_bytes"])+
                      "; CLI commands "+shown(reads["legacy_commands"])+"."])
        # API step execution and supplied log markers are distinct. A
        # reported REUSED marker, or a successful optional record step,
        # cannot prove that original acceptance was actually adopted.
        for job in r["original_executions"]:
            if not ARCH_JOB.fullmatch(job["name"]):
                continue
            steps={s["name"]:s for s in job["steps"]}
            if ARCH_TEST not in steps:
                continue
            test=steps[ARCH_TEST];build=steps.get(ARCH_BUILD,{})
            data=job.get("source_build",{})
            arch=data.get("architecture",{})
            lines.extend(["",f"Architecture job [{job['id']}]({job['url']}): "
                          f"test {test['state']} ({shown(test['elapsed_s'])} s); "
                          f"candidate build {build.get('state','NOT_OBSERVED')} ({shown(build.get('elapsed_s'))} s); "
                          f"compile {shown(data.get('compile_s'))} s; license/smoke {shown(data.get('license_smoke_s'))} s; "
                          f"supplied preparation marker {arch.get('mode','NOT_OBSERVED')}; "
                          f"receipt retention {shown(data.get('retained'))}."])
            for key in ("fallback","record_refused"):
                if key in data:
                    lines.append("Supplied "+key+" category: "+data[key]+".")
        slow=sorted((j for j in r["original_executions"] if j["execution_s"] is not None),
                    key=lambda j:j["execution_s"],reverse=True)[:5]
        if slow:
            lines.extend(["","Slowest observed original executions (run "+str(r["id"])+"):","",
                          "| Job | Attempt | Execution (s) | Created to start (s) | Modeled dependencies settled to start (s) |",
                          "| --- | ---: | ---: | ---: | ---: |"])
            for j in slow:
                lines.append(f"| [{j['id']}]({j['url']}) | {j['attempt']} | {j['execution_s']} | "
                             f"{shown(j['created_to_start_s'])} | {shown(j['timing']['dependency_to_start_s'])} |")
            lines.append("")
    lines.extend(["","Observed execution durations are not billing. Execution span and overlap cover completed original jobs only.",
                  "Dependency settlement is a route model, not an admission timestamp. Runner queue and approval wait are unknown without separate observations.",
                  "Pending/skipped or historical source evidence does not authorize acceptance."])
    return "\n".join(lines)+"\n"


def write_observed_dag_summary(run, jobs, *, summary_path, records=None):
    """Reuse the crosswalk's already-read all-attempt inventory, no extra GETs.
    Only an advisory snapshot of a still-running consumer; no gate changes.
    """
    if not summary_path:
        return
    try:
        source=run["head_sha"]
        groups=[{"attempt":n,"jobs":[j for j in jobs if j.get("run_attempt")==n]}
                for n in range(1,run["run_attempt"]+1)]
        for g in groups:g["total_count"]=len(g["jobs"])
        require(sum(g["total_count"] for g in groups)==len(jobs),"unbound observed jobs")
        data={"format":1,"repository":REPO,"source":source,"event":"pull_request",
              "inventory":"EXPLICIT_RUN","total_count":1,
              "runs":[{"run":run,"attempts":groups}]}
        result=report(data,source,"pull_request",provenance="OBSERVED_DAG_INVENTORY")
        summary=markdown_report(result)
        if records:
            rows=metrics.summarize(records)["rows"]
            summary+="\nCrosswalk invocation HTTP attempts observed: "+str(sum(r.get("attempts",0) for r in rows))+"; response bytes: "+str(sum(r.get("bytes_received",0) for r in rows))+".\n"
        with Path(summary_path).open("a",encoding="utf-8") as out:out.write(summary)
    except (ValueError,OSError,KeyError,TypeError,AttributeError):
        # Diagnostic output can never turn an original verified gate into
        # a failed gate or conceal an original failure.
        print("CI_DIAGNOSTIC_SUMMARY_UNAVAILABLE",file=sys.stderr)


def log_main(argv):
    p=argparse.ArgumentParser(description="Extract only sanitized supplied-job observations")
    p.add_argument("--log",type=Path,required=True)
    p.add_argument("--run-id",type=int,required=True)
    p.add_argument("--job-id",type=int,required=True)
    p.add_argument("--attempt",type=int,required=True)
    a=p.parse_args(argv)
    try:
        require(a.log.stat().st_size<=32*1024*1024,"supplied log exceeds bound")
        print(json.dumps(observe_log(a.log.read_text(encoding="utf-8"),a.run_id,a.job_id,a.attempt),sort_keys=True))
    except (ValueError,OSError,KeyError,TypeError):
        raise SystemExit("invalid supplied job log observation") from None


def native_compare_main(argv):
    p=argparse.ArgumentParser(description="Compare two exact original PR native runs, advisory only")
    p.add_argument("--before-source",required=True)
    p.add_argument("--after-source",required=True)
    p.add_argument("--base",required=True)
    p.add_argument("--pr",type=int,required=True)
    for side in ("before","after"):
        p.add_argument("--"+side+"-snapshot",type=Path,required=True)
        p.add_argument("--"+side+"-metrics",type=Path,required=True)
    a=p.parse_args(argv)
    def read(path,bound):
        require(path.stat().st_size<=bound,"comparison input exceeds bound")
        return load_json(path.read_bytes())
    try:
        result=native_perf.compare(read(a.before_snapshot,32*1024*1024),
                                   read(a.after_snapshot,32*1024*1024),
                                   a.before_source,a.after_source,a.base,a.pr,
                                   read(a.before_metrics,16*1024*1024),
                                   read(a.after_metrics,16*1024*1024))
        print(json.dumps(result,sort_keys=True))
    except (ValueError,KeyError,TypeError,OSError,RuntimeError):
        raise SystemExit("native comparison unavailable: inspect exact run and observation identity") from None


def main():
    if sys.argv[1:2]==["compare-native"]:
        return native_compare_main(sys.argv[2:])
    if sys.argv[1:2]==["observe-log"]:
        return log_main(sys.argv[2:])
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True)
    p.add_argument("--event",choices=sorted(EVENTS),required=True)
    p.add_argument("--pr",type=int)
    p.add_argument("--base")
    p.add_argument("--ref")
    p.add_argument("--run-id",type=int)
    p.add_argument("--root",type=Path,default=ROOT)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--snapshot",type=Path)
    g.add_argument("--live",action="store_true",help="use existing scoped GH_TOKEN")
    g.add_argument("--public",action="store_true",help="explicit independent anonymous diagnostic, never fallback")
    p.add_argument("--save-snapshot",type=Path)
    p.add_argument("--metrics",type=Path,help="JSON array of exact run/job/attempt observations from observe-log")
    p.add_argument("--summary",type=Path,help="write a new advisory Markdown summary")
    a=p.parse_args()
    observed=metrics.Metrics()
    try:
        if a.snapshot:
            require(not a.save_snapshot and a.run_id is None,"snapshot already supplies exact run selection")
            require(a.snapshot.stat().st_size<=32*1024*1024,"snapshot exceeds bound")
            data=load_json(a.snapshot.read_bytes())
        else:
            token=os.environ.get("GH_TOKEN") if a.live else None
            require(not a.live or bool(token),"scoped GH_TOKEN unavailable; use supplied snapshot")
            data=capture(Github(token,metrics=observed),a.source,a.event,a.run_id,pr=a.pr)
            if a.save_snapshot:
                # Complete raw authorized metadata is private by default.
                fd=os.open(a.save_snapshot,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(data,f,sort_keys=True)
        try:
            route=routes(a.root,a.source,a.event,a.base,a.ref)
        except (ValueError,OSError,subprocess.SubprocessError):
            route={"scope":"UNKNOWN","expected_workflows":{},"note":"Exact route commit unavailable; observed jobs only."}
        if a.metrics:
            require(a.metrics.stat().st_size<=16*1024*1024,"supplied observation file exceeds bound")
        supplied=load_json(a.metrics.read_bytes()) if a.metrics else None
        result=report(data,a.source,a.event,pr=a.pr,base=a.base,route=route,metric_records=supplied,
                      provenance="CALLER_SNAPSHOT" if a.snapshot else "AUTHENTICATED_READ" if a.live else "ANONYMOUS_READ")
        if a.summary:
            with a.summary.open("x",encoding="utf-8") as f:f.write(markdown_report(result))
        print(json.dumps(result,sort_keys=True))
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError):
        raise SystemExit("CI diagnostic unavailable: inspect exact source, inventory completeness and read authorization") from None
    finally:
        if not a.snapshot:observed.emit()


if __name__=="__main__":
    main()
