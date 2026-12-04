"""Source-bound human version decision without copying review JSON.

Read only a successful capture job's immutable artifact from the protected
workflow. Recompute the prior review scope from exact captures and current
verified inventory; the writer still independently recomputes its plan.
This is version review, not publication or native gate authorization.
"""
from datetime import datetime, timezone
import re
from pathlib import Path
import tempfile

import release_artifact_fetch as fetch
import release_candidate as candidate
import release_plan as planner
import release_version_plan as policy

WORKFLOW=".github/workflows/v1-release-orchestration.yml"
# UI decision covers all unresolved stable/RC comparisons for this exact source.
# If the comparisons need different semantics, legacy per-baseline JSON remains.
DECISIONS={"patch":("changed","unchanged"),"minor":("changed","contract"),
           "no-release":("unchanged","unchanged"),"major-or-unknown":("unknown","unknown")}
MAX_BUNDLE=64*1024*1024

def validate_choice(decision,run_id,attempt,reason):
    if decision=="automatic":
        policy.require(not run_id and not reason and attempt in ("", "1"),"unexpected manual review inputs")
        return None
    policy.require(decision in DECISIONS and isinstance(run_id,str) and re.fullmatch(r"[1-9][0-9]{0,19}",run_id)
                   and isinstance(attempt,str) and re.fullmatch(r"[1-9][0-9]{0,5}",attempt)
                   and isinstance(reason,str) and 0<len(reason.strip())<=1000
                   and not any(ord(x)<32 for x in reason),"manual decision requires original capture run, attempt and concise reason")
    return int(run_id),int(attempt)

def load_original(api,source,channel,run_id,attempt):
    run=api.get(f"actions/runs/{run_id}/attempts/{attempt}")
    policy.require(run.get("id")==run_id and run.get("run_attempt")==attempt
                   and run.get("head_sha")==source and run.get("head_branch")=="v1"
                   and run.get("event")=="workflow_dispatch"
                   and run.get("path","").split("@",1)[0]==WORKFLOW
                   and run.get("repository",{}).get("id")==candidate.REPO_ID
                   and run.get("head_repository",{}).get("id")==candidate.REPO_ID
                   and run.get("status")=="completed",
                   "original review capture invocation does not match current protected source")
    jobs=fetch.inventory(api,f"actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100","jobs")
    selected=[x for x in jobs if x.get("name")=="read-only-release-preparation"]
    policy.require(len(selected)==1,"missing original review capture job")
    job=selected[0]
    policy.require(job.get("run_id")==run_id and job.get("run_attempt")==attempt
                   and job.get("head_sha")==source and job.get("status")=="completed"
                   and job.get("conclusion")=="success"
                   and sum(x.get("name")=="Capture exact source without write credentials"
                           and x.get("status")=="completed" and x.get("conclusion")=="success"
                           for x in job.get("steps",[]))==1,
                   "original review capture job not established")
    name=f"v1-release-preparation-{run_id}-{attempt}"
    arts=fetch.inventory(api,f"actions/runs/{run_id}/artifacts?per_page=100","artifacts")
    selected=[x for x in arts if x.get("name")==name]
    policy.require(len(selected)==1,"missing or ambiguous original review artifact")
    meta=api.get("actions/artifacts/"+fetch.positive_id(selected[0]["id"]))
    policy.require(all(meta.get(k)==selected[0].get(k) for k in
                   ("id","name","digest","size_in_bytes","created_at","expires_at","expired","workflow_run")),
                   "review artifact metadata drift")
    wr=meta.get("workflow_run",{})
    policy.require(wr.get("id")==run_id and wr.get("head_sha")==source
                   and wr.get("repository_id")==candidate.REPO_ID
                   and wr.get("head_repository_id")==candidate.REPO_ID
                   and meta.get("expired") is False
                   and type(meta.get("size_in_bytes")) is int and 0<meta["size_in_bytes"]<=MAX_BUNDLE
                   and re.fullmatch(r"sha256:[0-9a-f]{64}",meta.get("digest","")),
                   "invalid original review artifact identity")
    created=candidate.timestamp(meta["created_at"])
    expires=candidate.timestamp(meta["expires_at"])
    policy.require(candidate.timestamp(job["started_at"])<=created<=candidate.timestamp(job["completed_at"])
                   and expires>datetime.now(timezone.utc),"review artifact expired or outside capture job")
    identity={"archive_size":meta["size_in_bytes"],"archive_sha256":meta["digest"][7:]}
    with tempfile.TemporaryDirectory(prefix="boxweave-review-capture-") as tmp:
        root=Path(tmp);archive=root/"capture.zip"
        api.archive(meta["id"],archive)
        fetch.extract_verified(archive,identity,root/"bundle","",names={"capture.json":MAX_BUNDLE})
        bundle=planner.load_json((root/"bundle/capture.json").read_bytes())
    policy.require(type(bundle.get("format")) is int and bundle["format"]==1 and bundle.get("source")==source and bundle.get("channel")==channel
                   and bundle.get("run_id")==run_id and bundle.get("attempt")==attempt
                   and bundle.get("audit",{}).get("advisory_status")=="review"
                   and bundle.get("reviews")=={} and bundle.get("review_origin") is None,
                   "not an original automatic review request")
    return bundle,{"run_id":run_id,"attempt":attempt,"artifact_id":meta["id"],
                   "archive_sha256":identity["archive_sha256"],
                   "packet_sha256":policy.fingerprint(bundle["audit"])}

def scope(plan):
    # Exact evidence comparison, ignoring only public/authenticated status and
    # unrelated occupancy counts, which the current writer checks independently.
    return {k:plan.get(k) for k in ("stable_baseline","rc_baseline","candidate_source",
            "baseline_fingerprint","candidate_fingerprint","paths_sha256",
            "contract_changes","classification","reason","decision_evidence","previous_rc_delta")}

def reviews_from_packet(prior,current,decision,reason,origin,actor):
    policy.require(scope(prior)==scope(current),"review packet changed; obtain current capture")
    policy.require(prior.get("advisory_status")=="review","review packet is not unresolved")
    product,semantics=DECISIONS[decision]
    policy.require(isinstance(actor,str) and bool(actor),"missing review actor")
    reviews={}
    for e in (current.get("decision_evidence"),(current.get("previous_rc_delta") or {}).get("decision_evidence")):
        if not e or e.get("kind")!="review":
            continue
        comparison={k:e[k] for k in ("baseline_source","candidate_source","baseline_fingerprint","candidate_fingerprint","paths_sha256")}
        # A no-release decision cannot contradict observed catalog change.
        policy.require(product!="unchanged" or comparison["baseline_fingerprint"]==comparison["candidate_fingerprint"],
                       "no-release decision contradicts observed contract delta")
        policy.require(semantics!="unchanged" or comparison["baseline_fingerprint"]==comparison["candidate_fingerprint"],
                       "Patch decision contradicts observed contract delta")
        reviews[e["baseline_source"]]={**comparison,"product":product,"semantics":semantics,
            "reason":reason.strip(),"evidence":[f"https://github.com/vanishs/boxweave/actions/runs/{origin['run_id']}",
            "Reviewed capture artifact "+str(origin["artifact_id"])+" SHA256 "+origin["archive_sha256"],
            "Reviewed packet SHA256 "+origin["packet_sha256"],"Protected dispatch actor: "+actor]}
    policy.require(bool(reviews),"version conflict needs reconciliation, not behavioral override")
    return reviews


def summary(plan):
    """Bounded human-readable view; the artifact retains the entire evidence."""
    lines=[]
    for key,label in (("stable_baseline","Stable baseline"),("rc_baseline","Previous RC")):
        value=plan.get(key)
        if value:
            lines.append(f"{label}: {value['tag']} at `{value['source']}`.")
    for key,label in (("decision_evidence","Stable comparison"),("previous_rc_delta","Previous RC comparison")):
        value=plan.get(key)
        if not value:
            continue
        evidence=value.get("decision_evidence") if key=="previous_rc_delta" else value
        if not evidence:
            continue
        lines.extend(["",f"### {label}",f"Classification: {evidence['kind']}. {evidence['reason']}"])
        roles={}
        for item in evidence.get("decisions",[]):
            roles.setdefault(item["role"],[]).append(item["path"])
        for role,paths in sorted(roles.items()):
            lines.append(f"- {role}: {len(paths)} path(s)")
            if role=="unresolved-runtime-or-packaging-input":
                for path in paths[:30]:
                    lines.append("  - "+repr(path))
                if len(paths)>30:
                    lines.append("  - Additional paths in capture artifact.")
        differences=plan.get("contract_changes",[]) if key=="decision_evidence" else value.get("differences",[])
        if differences:
            lines.append(f"- Observable catalog changes: {len(differences)}")
            for d in differences[:30]:
                lines.append("  - "+repr(d["collection"]+" / "+d["identity"]+" / "+d["change"]))
    return "\n".join(lines)+"\n\n"
