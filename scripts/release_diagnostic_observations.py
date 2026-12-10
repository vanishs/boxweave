"""One-shot, read-only original run and public release observations.

Only recorded original invocations are inspected. Metadata is not archive
byte verification, current acceptance, authorization or permission to retry.
A missing public release does not prove draft/tag absence.
"""
from datetime import datetime,timezone
import release_artifact_fetch as fetch
import release_candidate as candidate
import release_version_plan as policy
from release_build_claim import artifact_name
from release_publication_http import HttpFailure
from release_status import failure

WORKFLOW=".github/workflows/v1-release-orchestration.yml"
RUN_STATES={"queued","in_progress","completed","waiting","requested","pending"}
CONCLUSIONS={"success","failure","cancelled","skipped","timed_out","action_required","neutral","stale","startup_failure"}

def safe_status(value,allowed):
    return value if value in allowed else "unknown"

def run_observation(api,claim,run_id,attempt,dispatch,*,build=False):
    prefix=f"actions/runs/{run_id}/attempts/{attempt}"
    run=api.get(prefix)
    policy.require(run.get("id")==run_id and run.get("run_attempt")==attempt
                   and run.get("head_sha")==dispatch and run.get("head_branch")=="v1"
                   and run.get("event")=="workflow_dispatch"
                   and run.get("path","").split("@",1)[0]==WORKFLOW
                   and run.get("repository",{}).get("id")==candidate.REPO_ID
                   and run.get("head_repository",{}).get("id")==candidate.REPO_ID,
                   "diagnostic original run identity mismatch")
    result={"run_id":run_id,"attempt":attempt,"dispatch_source":dispatch,
            "status":safe_status(run.get("status"),RUN_STATES),
            "conclusion":safe_status(run.get("conclusion"),CONCLUSIONS),
            "scope":"ORIGINAL_INVOCATION_METADATA_ONLY"}
    jobs=fetch.inventory(api,prefix+"/jobs?per_page=100","jobs")
    policy.require(all(x.get("run_id")==run_id and x.get("run_attempt")==attempt
                       and x.get("head_sha")==dispatch for x in jobs),
                   "diagnostic job identity mismatch")
    names={"prepared-exact-native-crosswalk","protected-exact-candidate-publication",
           "prepare-exact-publication-review","protected-release-metadata-closeout"}
    if claim.get("format")==2:
        names.add("verify-original-prepared-candidate")
    result["selected_jobs"]=[{"name":x["name"],"id":x["id"],
                              "status":safe_status(x.get("status"),RUN_STATES),
                              "conclusion":safe_status(x.get("conclusion"),CONCLUSIONS)}
                             for x in jobs if x.get("name") in names]
    result["job_counts"]={s:sum(x.get("conclusion")==s for x in jobs) for s in sorted(CONCLUSIONS)
                          if any(x.get("conclusion")==s for x in jobs)}
    arts=fetch.inventory(api,f"actions/runs/{run_id}/artifacts?per_page=100","artifacts")
    wanted={"acceptance":f"prepared-native-crosswalk-{run_id}-{attempt}",
            "review":f"prepared-review-template-{run_id}-{attempt}",
            "seal":f"prepared-candidate-seal-{run_id}-{attempt}",
            "publication_review":f"prepared-publication-review-{run_id}-{attempt}"}
    if build:
        wanted.update(package=artifact_name(claim),amd64=artifact_name(claim,"amd64"),
                      arm64=artifact_name(claim,"arm64"))
    artifacts={}
    for role,name in wanted.items():
        matches=[x for x in arts if x.get("name")==name]
        policy.require(len(matches)<=1,"diagnostic original artifact ambiguous")
        if not matches:
            artifacts[role]={"status":"NOT_OBSERVED_IN_INVENTORY"}
            continue
        meta=matches[0]
        owner=meta.get("workflow_run") or {}
        policy.require(candidate.positive(meta.get("id")) and owner.get("id")==run_id
                       and owner.get("head_sha")==dispatch and owner.get("repository_id")==candidate.REPO_ID
                       and owner.get("head_repository_id")==candidate.REPO_ID
                       and type(meta.get("expired")) is bool,
                       "diagnostic artifact provenance mismatch")
        expires=candidate.timestamp(meta.get("expires_at"))
        status="EXPIRED" if meta["expired"] or expires<=datetime.now(timezone.utc) else "PRESENT_METADATA_ONLY"
        artifacts[role]={"status":status,"artifact_id":meta["id"],"expires_at":expires.isoformat()}
    result["artifacts"]=artifacts
    # Pending deployments is a run-level endpoint, not attempt-scoped. Only
    # report it when current attempt matches the exact original invocation.
    result["current_attempt"]=None
    result["pending_publication_review"]="NOT_CHECKED"
    try:
        current=api.get(f"actions/runs/{run_id}")
        policy.require(current.get("id")==run_id and current.get("head_sha")==dispatch
                       and current.get("repository",{}).get("id")==candidate.REPO_ID
                       and current.get("head_repository",{}).get("id")==candidate.REPO_ID
                       and candidate.positive(current.get("run_attempt")),
                       "diagnostic current run identity mismatch")
        result["current_attempt"]=current["run_attempt"]
        result["current_status"]=safe_status(current.get("status"),RUN_STATES)
        if current["run_attempt"]==attempt and current.get("status")!="completed":
            pending=api.get(f"actions/runs/{run_id}/pending_deployments")
            policy.require(isinstance(pending,list) and len(pending)<=100,"invalid pending deployment metadata")
            selected=[x for x in pending if x.get("environment",{}).get("name")=="boxweave-release-publication"]
            policy.require(len(selected)<=1,"ambiguous pending publication environment")
            result["pending_publication_review"]="PENDING" if selected else "NOT_OBSERVED"
    except (ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError) as exc:
        result["pending_publication_review"]="OBSERVATION_UNAVAILABLE"
        result["pending_observation_reason"]=failure(exc,"diagnostics",{})["status"]
    return result

def observe(row,actions,reader):
    claim=row.get("candidate_build")
    out={"scope":"ONE_SHOT_REMOTE_METADATA_NOT_ACCEPTANCE",
         "observed_at":datetime.now(timezone.utc).isoformat(),"original_runs":[],
         "archive_bytes_verified":False,"fresh_acceptance_verified":False,
         "authorization_verified":False,"later_resume_runs":"NOT_DISCOVERED_OR_INFERRED"}
    if claim:
        selected={(claim["run_id"],claim["attempt"],claim["dispatch_source"]):True}
        approval=(row.get("publication") or {}).get("approval",{})
        a=(approval.get("acceptance_run_id"),approval.get("acceptance_attempt"),approval.get("acceptance_dispatch_source"))
        if candidate.positive(a[0]) and candidate.positive(a[1]) and isinstance(a[2],str) and policy.SHA.fullmatch(a[2]):
            selected.setdefault(a,False)
        for (run,attempt,dispatch),build in selected.items():
            try:
                out["original_runs"].append(run_observation(actions,claim,run,attempt,dispatch,build=build))
            except (ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError) as exc:
                out["original_runs"].append({"run_id":run,"attempt":attempt,"status":"OBSERVATION_UNAVAILABLE",
                                               "reason":failure(exc,"diagnostics",{})["status"]})
    tag=row["plan"].get("tag")
    if tag:
        try:
            rel=reader.public_release(tag)
            policy.require(rel.get("tag_name")==tag and rel.get("draft") is False and candidate.positive(rel.get("id")),
                           "unexpected public release metadata")
            try:
                source=reader.public_tag(tag)
            except (ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError):
                source=None
            out["public_release"]={"status":"VISIBLE_METADATA_ONLY","release_id":rel["id"],
                                     "tag_source":source,"matches_prepared_source":source==row.get("merged_source"),
                                     "matches_recorded_release_id":rel["id"]==row.get("release_id")}
        except HttpFailure as exc:
            if exc.status==404:
                out["public_release"]={"status":"PUBLIC_LOOKUP_404","draft_or_tag_absence_established":False}
            else:
                out["public_release"]={"status":"OBSERVATION_UNAVAILABLE","reason":failure(exc,"diagnostics",{})["status"]}
        except (ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError) as exc:
            out["public_release"]={"status":"OBSERVATION_UNAVAILABLE","reason":failure(exc,"diagnostics",{})["status"]}
    return out

def guidance(row,result,obs):
    """Prioritize exact observed facts, never imply verified absence or PASS."""
    runs=obs["original_runs"]
    visible=obs.get("public_release",{})
    if visible.get("status")=="VISIBLE_METADATA_ONLY":
        if visible.get("tag_source") is None:
            return "PUBLIC_TAG_UNVERIFIED","Public release metadata is visible but its exact tag source was not established. Read back original effects before mutation."
        if visible.get("matches_prepared_source") is not True or visible.get("matches_recorded_release_id") is not True:
            return "PUBLIC_IDENTITY_CONFLICT","Public metadata differs from recorded original identity. Inspect before any effect."
        if row["state"]=="PUBLISHING":
            return "PUBLIC_RECONCILIATION_REQUIRED","Original public release metadata is visible. Resume independent public byte readback; do not republish."
    if row["state"]=="PUBLISHED" and visible.get("status")=="PUBLIC_LOOKUP_404":
        return "PUBLIC_READBACK_DISCREPANCY","Journal records publication but public lookup returned 404. Investigate original release; do not republish or declare current delivery verified."
    if row["state"]=="PUBLISHED" and visible.get("status")=="OBSERVATION_UNAVAILABLE":
        return "PUBLIC_READBACK_UNAVAILABLE","Recorded publication remains intact; current public metadata could not be verified."
    if row["state"] in ("SOURCE_READY","PUBLISHING"):
        if any(r.get("current_attempt") is not None and r["current_attempt"]!=r["attempt"] for r in runs):
            return "ORIGINAL_ATTEMPT_DRIFT","A newer attempt exists. Inspect its effects and retain the recorded original artifact identity; never adopt rebuilt bytes."
        if any(r.get("pending_publication_review")=="PENDING" for r in runs):
            return "AWAITING_ENVIRONMENT_REVIEW","The original invocation has a pending publication Environment review. Inspect the exact review evidence and configured approval mode; approve or reject there only after review. Do not start another release."
        if any(r.get("current_status") in ("queued","in_progress","waiting","requested","pending")
               and r.get("current_attempt")==r.get("attempt") for r in runs):
            return "ORIGINAL_RUN_ACTIVE","Original run remains active. Inspect its job progress; do not dispatch another build."
        if any(any(r.get("artifacts",{}).get(k,{}).get("status")=="EXPIRED" for k in ("package","amd64","arm64","acceptance")) for r in runs):
            action=("Inspect before reviewed pre-publication retirement; do not rebuild the original claim."
                    if row["state"]=="SOURCE_READY" else "Publication has started; reconcile the original effects. Retirement and rebuilding are prohibited.")
            return "ORIGINAL_EVIDENCE_EXPIRED","Original artifact metadata indicates expiration. "+action
        if row["state"]=="SOURCE_READY" and any(r.get("artifacts",{}).get(k,{}).get("status")=="NOT_OBSERVED_IN_INVENTORY"
               for r in runs for k in ("package","amd64","arm64")):
            return "ORIGINAL_ARTIFACT_NOT_OBSERVED","Original build archive metadata was not observed. Verify the original producer and artifact inventory; never substitute a new build."
        if row["state"]=="SOURCE_READY" and row["plan"].get("version_mode")=="rc-tag-only-v1":
            if row.get("candidate_seal_sha256"):
                return "ORIGINAL_RC_DISTRIBUTION_RETAINED","Use resume_publication for the original RC seal, exact package and applicable authorization. Native lifecycle is NOT_RUN; no rebuild."
            return "ORIGINAL_RC_PACKAGE_RECOVERY","Use resume with the original RC intent to verify and bind its reserved package. Do not select a new branch head."
        if row["state"]=="SOURCE_READY" and any(r.get("artifacts",{}).get("acceptance",{}).get("status")=="PRESENT_METADATA_ONLY"
               and any(j["name"]=="prepared-exact-native-crosswalk" and j["conclusion"]=="success" for j in r["selected_jobs"]) for r in runs):
            return "ORIGINAL_ACCEPTANCE_RETAINED","A successful original crosswalk and unexpired report are observed. Use original publication resume only after exact report/asset and approval verification; no rebuild."
        if row["state"]=="SOURCE_READY" and row.get("candidate_seal_sha256") and any(
                r.get("current_status")=="completed" and r.get("current_attempt")==r.get("attempt")
                and r.get("artifacts",{}).get("acceptance",{}).get("status")=="NOT_OBSERVED_IN_INVENTORY"
                and all(r.get("artifacts",{}).get(k,{}).get("status")=="PRESENT_METADATA_ONLY" for k in ("package","amd64","arm64"))
                and any(j["name"]=="prepared-exact-native-crosswalk" and j["conclusion"] in ("failure","cancelled","skipped") for j in r["selected_jobs"])
                for r in runs):
            return "ORIGINAL_CROSSWALK_RECONSTRUCTION_POSSIBLE","Use resume_publication with the original intent. Fresh protected controller must independently reverify all original lane archives, both architecture origins, seal and exact quality; missing or invalid proof blocks publication. No rebuild or approval inferred."
    return result["status"],result["next_action"]
