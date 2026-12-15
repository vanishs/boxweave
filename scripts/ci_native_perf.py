"""Advisory native build adoption and matched original-run timings."""
from collections import Counter
import math
import re

import ci_native_modes as modes

SOURCES = ("LOCAL", "VERIFIED_SAME_RUN")
COMPONENTS = ("image", "system", "go", "tools", "packages", "locale", "paths")
DETAIL_COMPONENTS = ("kernel", "machine", "uid", "python", "packages_compiler",
                     "packages_libc", "packages_kernel", "packages_native", "packages_other")
REASONS = {
    "PREFILTER_UNAVAILABLE", "PREFILTER_INVALID", "PREFILTER_IDENTITY",
    "PREFILTER_ENVIRONMENT", "PREFILTER_TOOLCHAIN", "RUNTIME_ABI",
    "RUN_IDENTITY", "RUN_NOT_ACTIVE", "PR_ASSOCIATION", "PR_ASSOCIATION_PENDING",
    "JOB_INVENTORY", "JOB_VISIBILITY_PENDING", "JOB_IDENTITY",
    "PRODUCER_NOT_SUCCESS", "PRODUCER_STEP_NOT_SUCCESS",
    "CONSUMER_VISIBILITY_PENDING", "CONSUMER_NOT_ACTIVE",
    "ARTIFACT_UNAVAILABLE", "ARTIFACT_METADATA_DRIFT", "MANIFEST_ENVIRONMENT",
    "MANIFEST_MISMATCH", "ORIGINAL_BINDING_DRIFT", "CONSUMER_INPUT_DRIFT",
    "VALIDATION_OR_READ_UNAVAILABLE", "LEGACY_RUN_IDENTITY", "LEGACY_MANIFEST",
}
LANE = re.compile(r"n2-(?:critical|mapped|independent) / installed-lifecycle \((scoped(?:-[a-z0-9-]+)?)\)")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
STAMP = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z\s*")
SHA256 = re.compile(r"[a-f0-9]{64}")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def parse(raw):
    """Extract literal, fixed-schema observations, never raw failure text."""
    from release_plan import load_json
    result = {}
    def add(key, value):
        require(key not in result, "duplicate native build observation")
        result[key] = value
    for original in raw.splitlines():
        line = STAMP.sub("", ANSI.sub("", original))
        m = re.fullmatch(r"N2_(CANDIDATE|N3|N4)_BUILD_SOURCE=(LOCAL|VERIFIED_SAME_RUN)", line)
        if m:
            add(m[1].lower(), m[2])
            continue
        m = re.fullmatch(r"NATIVE_BUILD_SHARED=VERIFIED artifact_id=([1-9][0-9]*) bytes=([1-9][0-9]*) elapsed_s=([0-9]+(?:\.[0-9]+)?)", line)
        if m:
            add("acquisition", {"status":"VERIFIED","artifact_id":int(m[1]),"bytes":int(m[2]),"elapsed_s":float(m[3])})
            continue
        m = re.fullmatch(r"NATIVE_BUILD_SHARED(_RECHECK)?=FALLBACK reason=([A-Z_]+)", line)
        if m:
            if m[1]:
                add("recheck", m[2])
            else:
                add("acquisition", {"status":"FALLBACK","reason":m[2]})
            continue
        m = re.fullmatch(r"NATIVE_BUILD_RECOVERY_RECHECK=FALLBACK reason=([A-Z_]+)", line)
        if m:
            add("recovery_recheck", m[1])
            continue
        if line == "exact active same-run PR DAG identity not established":
            add("acquisition", {"status":"FALLBACK","reason":"LEGACY_RUN_IDENTITY"})
        elif line == "shared build manifest mismatch":
            add("acquisition", {"status":"FALLBACK","reason":"LEGACY_MANIFEST"})
        elif line == "NATIVE_BUILD_RUN_STATUS=QUEUED_WITH_ACTIVE_LANE":
            result["queued_with_active_lane"] = True
        elif line.startswith("NATIVE_BUILD_VISIBILITY_RETRY="):
            reason = line.split("=", 1)[1]
            require(reason in REASONS, "invalid visibility reason")
            result.setdefault("visibility_retries", []).append(reason)
        elif line.startswith("NATIVE_BUILD_ENV_DETAIL="):
            add("environment_detail", load_json(line.split("=", 1)[1]))
        elif line.startswith("NATIVE_BUILD_INPUT="):
            obj = load_json(line.split("=", 1)[1])
            add("inputs", obj)
    validate(result)
    return result


def validate(obj):
    require(isinstance(obj, dict) and set(obj) <= {
        "candidate", "n3", "n4", "acquisition", "recheck", "recovery_recheck", "queued_with_active_lane",
        "visibility_retries", "inputs", "environment_detail"}, "invalid native observation fields")
    for key in ("candidate", "n3", "n4"):
        if key in obj:
            require(obj[key] in SOURCES, "invalid build source")
    if "acquisition" in obj:
        a = obj["acquisition"]
        require(isinstance(a, dict), "invalid acquisition")
        if a.get("status") == "VERIFIED":
            require(set(a) == {"status","artifact_id","bytes","elapsed_s"}
                    and type(a["artifact_id"]) is int and 0<a["artifact_id"]<10**20
                    and type(a["bytes"]) is int and 0<a["bytes"]<=210*1024*1024
                    and type(a["elapsed_s"]) in (int,float) and math.isfinite(a["elapsed_s"])
                    and 0<=a["elapsed_s"]<=1800, "invalid verified acquisition")
        else:
            require(set(a)=={"status","reason"} and a["status"]=="FALLBACK"
                    and a["reason"] in REASONS, "invalid fallback")
    for key in ("recheck", "recovery_recheck"):
        if key in obj:
            require(obj[key] in REASONS, "invalid recheck")
    if "queued_with_active_lane" in obj:
        require(obj["queued_with_active_lane"] is True, "invalid active-lane observation")
    if "visibility_retries" in obj:
        r=obj["visibility_retries"]
        require(isinstance(r,list) and len(r)<=4 and all(x in REASONS for x in r), "invalid retries")
    for field, keys in (("inputs", COMPONENTS), ("environment_detail", DETAIL_COMPONENTS)):
        if field not in obj:
            continue
        x=obj[field]
        require(isinstance(x,dict) and set(x)=={"role","components"}
                and x["role"] in ("producer","consumer") and isinstance(x["components"],dict)
                and set(x["components"])==set(keys)
                and all(isinstance(v,str) and SHA256.fullmatch(v) for v in x["components"].values()),
                "invalid sanitized input digests")
    return obj


def native_cohort(snapshot, source, base, pr, observations):
    # Use the existing complete run/attempt/original job verifier. This helper
    # cannot bind a fabricated alias or turn a green fallback into adoption.
    import ci_run_report as ci
    # Use exact committed route when present; never infer from a different
    # checkout or assume unknown route metadata.
    try:
        route=ci.routes(ci.ROOT,source,"pull_request",base)
    except (ValueError,OSError,ci.subprocess.SubprocessError):
        route=None
    value = ci.report(snapshot,source,"pull_request",pr=pr,base=base,route=route,metric_records=observations)
    require(len(value["runs"])==1,"one explicit run per cohort")
    run=value["runs"][0]
    require(run["path"]==ci.DAG and run["attempt"]==1
            and run["association"]=="EXACT_CURRENT_ASSOCIATION","not an exact first-attempt PR native cohort")
    raw=snapshot["runs"][0]["attempts"][0]["jobs"]
    raw_by_id={j["id"]:j for j in raw}
    producer=next((j for j in run["original_executions"] if j["name"]=="native-build"),None)
    producer_raw=raw_by_id.get(producer["id"]) if producer else None
    producer_end=ci.stamp(producer_raw.get("completed_at")) if producer and producer["state"]=="REPORTED_SUCCESS" else None
    producer_inputs=producer.get("native_build",{}).get("inputs") if producer else None
    producer_detail=producer.get("native_build",{}).get("environment_detail") if producer else None
    lanes={}
    for job in run["original_executions"]:
        m=LANE.fullmatch(job["name"])
        if not m:continue
        lane=m[1]
        require(lane in modes.modes("pr") and lane not in lanes,"foreign or duplicate native lane")
        native=job.get("native_build",{})
        require(lane == "scoped" or not any(key in native for key in ("n4", "recovery_recheck")),
                "foreign installed recovery observation")
        stage={}
        for entry in job.get("stage_timings",[]):
            require(entry["stage"] not in stage,"duplicate lane stage")
            stage[entry["stage"]]=entry["elapsed_s"]
        start=ci.stamp(raw_by_id[job["id"]].get("started_at"))
        steps={s["name"]:s["elapsed_s"] for s in job["steps"]}
        acquisition=native.get("acquisition",{})
        reasons=[x for x in (acquisition.get("reason"),native.get("recheck"),
                             native.get("recovery_recheck")) if x]
        # Effective sharing is actual N3 use AND verified acquisition,
        # not the upload, a successful optional step, or guessed absence.
        adoption=("VERIFIED" if native.get("n3")=="VERIFIED_SAME_RUN" and acquisition.get("status")=="VERIFIED" and not native.get("recheck")
                  else "LOCAL" if native.get("n3")=="LOCAL" else "UNKNOWN")
        recovery_adoption = ("VERIFIED" if native.get("n4") == "VERIFIED_SAME_RUN"
                             and acquisition.get("status") == "VERIFIED"
                             and not native.get("recovery_recheck")
                             else "LOCAL" if native.get("n4") == "LOCAL" else "UNKNOWN")
        consumer_inputs=native.get("inputs")
        mismatch=None
        if producer_inputs and consumer_inputs and producer_inputs["role"]=="producer" and consumer_inputs["role"]=="consumer":
            mismatch=[key for key in COMPONENTS if producer_inputs["components"][key]!=consumer_inputs["components"][key]]
        detail=native.get("environment_detail")
        detail_mismatch=None
        if producer_detail and detail and producer_detail["role"]=="producer" and detail["role"]=="consumer":
            detail_mismatch=[key for key in DETAIL_COMPONENTS if producer_detail["components"][key]!=detail["components"][key]]
        lanes[lane]={"job_id":job["id"],"state":job["state"],"execution_s":job["execution_s"],
                     "created_to_start_s":job["created_to_start_s"],
                     "producer_completed_to_start_s":ci.seconds(producer_end,start)
                         if producer_end and start and start>=producer_end else None,
                     "timing":job["timing"],
                     "read_metrics":job.get("read_metrics",{"state":"NOT_OBSERVED"}),
                     "acquire_step_s":steps.get("Verify optional exact PR development build"),
                     "native_step_s":steps.get("Exact-head native bootstrap, Scoped install, recovery and retirement"),
                     "adoption":adoption,"candidate_source":native.get("candidate"),"n3_source":native.get("n3"),
                     "recovery_adoption":recovery_adoption,"n4_source":native.get("n4"),
                     "acquisition":acquisition or None,"fallback_reasons":reasons,
                     "fingerprint_mismatches":mismatch,"environment_detail_mismatches":detail_mismatch,"stages":stage}
    coverage=Counter(x["adoption"] for x in lanes.values())
    reasons=Counter(reason for row in lanes.values() for reason in row["fallback_reasons"])
    transfer=[x["acquisition"]["bytes"] for x in lanes.values()
              if x["acquisition"] and x["acquisition"].get("status")=="VERIFIED"]
    return {"source":source,"run_id":run["id"],"state":run["state"],
            "wall_s":run["created_to_last_update_s"],"runner_s":run["observed_execution_s"],
            "timed_jobs":run["timed_jobs"],"untimed_jobs":run["untimed_jobs"],
            "execution_window":run["execution_window"],"log_coverage":run["log_coverage"],
            "verified_acquisition_archive_bytes":sum(transfer) if transfer else None,
            "verified_acquisition_count":len(transfer),
            "producer_execution_s":producer.get("execution_s") if producer else None,
            "expected_lanes":len(modes.modes("pr")),"observed_lanes":len(lanes),
            "verified":coverage["VERIFIED"],"local":coverage["LOCAL"],
            "unknown":coverage["UNKNOWN"]+len(modes.modes("pr"))-len(lanes),
            "fallback_reasons":dict(sorted(reasons.items())),"job_read_metrics":value["metrics"],
            "lanes":lanes}


def compare(before,after,before_source,after_source,base,pr,before_observations,after_observations):
    a=native_cohort(before,before_source,base,pr,before_observations)
    b=native_cohort(after,after_source,base,pr,after_observations)
    require(a["run_id"]!=b["run_id"],"comparison requires distinct original runs")
    paired=[]
    for lane in sorted(a["lanes"].keys()&b["lanes"].keys()):
        x,y=a["lanes"][lane],b["lanes"][lane]
        stages={k:{"before_s":x["stages"][k],"after_s":y["stages"][k],
                    "delta_s":y["stages"][k]-x["stages"][k]}
                for k in sorted(x["stages"].keys()&y["stages"].keys())}
        paired.append({"lane":lane,"before_job":x["job_id"],"after_job":y["job_id"],
                       "before_execution_s":x["execution_s"],"after_execution_s":y["execution_s"],
                       "before_adoption":x["adoption"],"after_adoption":y["adoption"],
                       "before_recovery_adoption":x["recovery_adoption"],
                       "after_recovery_adoption":y["recovery_adoption"],
                       "before_timing":x["timing"],"after_timing":y["timing"],
                       "before_read_metrics":x["read_metrics"],"after_read_metrics":y["read_metrics"],
                       "stages":stages})
    return {"format":1,"scope":"ADVISORY_NATIVE_COMPARISON","same_source":before_source==after_source,
            "base":base,"pr":pr,"before":a,"after":b,"paired":paired,
            "note":"Original first attempts only; observed job time is not billing. Timing is not a causal estimate or exact queue/critical path. Missing observations are unknown; no acceptance authority."}
