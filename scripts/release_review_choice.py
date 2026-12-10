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
# Each actual comparison has an independent, source-bound operator choice.
DECISIONS={"patch":("changed","unchanged"),"minor":("changed","contract"),
           "no-release":("unchanged","unchanged"),"major-or-unknown":("unknown","unknown")}
MAX_BUNDLE=64*1024*1024

def valid_reason(reason):
    return (isinstance(reason,str) and 0<len(reason.strip())<=1000
            and not any(ord(x)<32 for x in reason))


def validate_choices(stable,rc,run_id,attempt,stable_reason,rc_reason,*,capture_only=False):
    policy.require(type(capture_only) is bool,"invalid capture-only mode")
    choices={"stable":(stable,stable_reason),"rc":(rc,rc_reason)}
    for role,(decision,reason) in choices.items():
        policy.require(decision in ("automatic",*DECISIONS),f"invalid {role} review decision")
        policy.require((not reason if decision=="automatic" else valid_reason(reason)),
                       f"{role} review reason must match its explicit decision")
    if stable==rc=="automatic":
        policy.require(not run_id and attempt in ("","1"),"unexpected manual review inputs")
        return None
    policy.require(not capture_only,"capture-only cannot apply review decisions")
    policy.require(isinstance(run_id,str) and re.fullmatch(r"[1-9][0-9]{0,19}",run_id)
                   and isinstance(attempt,str) and re.fullmatch(r"[1-9][0-9]{0,5}",attempt),
                   "manual decision requires original capture run and attempt")
    return int(run_id),int(attempt)


def selected_choices(stable,rc,stable_reason,rc_reason):
    return {role:{"decision":decision,"reason":reason.strip()}
            for role,decision,reason in (("stable",stable,stable_reason),("rc",rc,rc_reason))
            if decision!="automatic"}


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
                   and bundle.get("reviews")=={} and bundle.get("review_origin") is None,
                   "not an original automatic review request")
    capture_only=bundle.get("capture_only",False)
    status=bundle.get("audit",{}).get("advisory_status")
    policy.require(type(capture_only) is bool and
                   (status=="review" or capture_only and status in ("proposed","no_release")),
                   "not an original automatic review request")
    if capture_only:
        # A deliberate preflight may override an already resolved comparison
        # only if the exact original invocation demonstrably had no writer.
        preparation=[j for j in jobs if j.get("name")=="protected-version-preparation"]
        policy.require(len(preparation)==1 and preparation[0].get("run_id")==run_id
                       and preparation[0].get("run_attempt")==attempt
                       and preparation[0].get("head_sha")==source
                       and preparation[0].get("status")=="completed"
                       and preparation[0].get("conclusion")=="skipped",
                       "capture-only original preparation was not skipped")
    return bundle,{"run_id":run_id,"attempt":attempt,"artifact_id":meta["id"],
                   "archive_sha256":identity["archive_sha256"],
                   "packet_sha256":policy.fingerprint(bundle["audit"])}

def scope(plan):
    # Exact evidence comparison, ignoring only public/authenticated status and
    # unrelated occupancy counts, which the current writer checks independently.
    return {k:plan.get(k) for k in ("stable_baseline","rc_baseline","candidate_source",
            "baseline_fingerprint","candidate_fingerprint","paths_sha256",
            "contract_changes","classification","reason","decision_evidence","previous_rc_delta",
            "rc_origin","version_mode","source_version")}

def comparisons(plan):
    return {"stable":plan.get("decision_evidence"),
            "rc":(plan.get("previous_rc_delta") or {}).get("decision_evidence")}


def behavioral_review_roles(plan):
    evidence=comparisons(plan)
    unresolved=[role for role,e in evidence.items() if e and e.get("kind")=="review"]
    # A nonapplicable RC may itself be unresolved while the final advisory
    # result is blocked on VERSION or a tag. Do not mistake that for a
    # behavioral override opportunity.
    if plan.get("classification")=="review" and "stable" in unresolved:
        return unresolved
    if plan.get("reason")=="Previous RC delta needs review" and "rc" in unresolved:
        return ["rc"]
    return []


def distinct_baselines(evidence):
    sources=[e["baseline_source"] for e in evidence.values() if e is not None]
    policy.require(len(sources)==len(set(sources)),"ambiguous shared baseline source")


def review_for(e,choice,origin,actor):
    product,semantics=DECISIONS[choice["decision"]]
    comparison={k:e[k] for k in ("baseline_source","candidate_source","baseline_fingerprint",
                                 "candidate_fingerprint","paths_sha256")}
    # Catalog facts cannot be overridden by a contradictory decision.
    policy.require(product!="unchanged" or comparison["baseline_fingerprint"]==comparison["candidate_fingerprint"],
                   "no-release decision contradicts observed contract delta")
    policy.require(semantics!="unchanged" or comparison["baseline_fingerprint"]==comparison["candidate_fingerprint"],
                   "Patch decision contradicts observed contract delta")
    return {**comparison,"product":product,"semantics":semantics,
            "reason":choice["reason"],"evidence":[f"https://github.com/vanishs/boxweave/actions/runs/{origin['run_id']}",
            "Reviewed capture artifact "+str(origin["artifact_id"])+" SHA256 "+origin["archive_sha256"],
            "Reviewed packet SHA256 "+origin["packet_sha256"],"Protected dispatch actor: "+actor]}


def reviews_from_packet(prior,current,choices,origin,actor,*,capture_only=False):
    policy.require(scope(prior)==scope(current),"review packet changed; obtain current capture")
    status=prior.get("advisory_status")
    policy.require(status=="review" or capture_only and status in ("proposed","no_release"),
                   "review packet is not an eligible automatic capture")
    evidence=comparisons(current)
    # Pure VERSION, occupied tag, or reservation conflicts are not behavioral
    # decisions, even when the owner requested a read-only preflight.
    policy.require(status!="review" or behavioral_review_roles(prior),
                   "version conflict needs reconciliation, not behavioral override")
    distinct_baselines(evidence)
    policy.require(isinstance(actor,str) and bool(actor),"missing review actor")
    policy.require(isinstance(choices,dict) and choices and set(choices)<={"stable","rc"},
                   "missing or invalid comparison review choices")
    reviews={}
    for role,choice in choices.items():
        policy.require(isinstance(choice,dict) and set(choice)=={"decision","reason"}
                       and choice["decision"] in DECISIONS and valid_reason(choice["reason"]),
                       f"invalid {role} review choice")
        e=evidence[role]
        policy.require(e is not None,f"{role} comparison is absent; leave its decision automatic")
        policy.require(e.get("kind")=="review" or capture_only,
                       f"{role} comparison already resolved; use a capture-only run for a deliberate override")
        review=review_for(e,choice,origin,actor)
        source=review["baseline_source"]
        policy.require(source not in reviews,"ambiguous shared baseline source")
        reviews[source]=review
    return reviews


def comparison_identity(plan):
    # Only exact identity/provenance facts, not advisory occupancy or outcome.
    # An authenticated reservation conflict is allowed to stop the plan.
    keys=("baseline_source","candidate_source","baseline_fingerprint",
          "candidate_fingerprint","paths_sha256","delta_sha256","review_sha256")
    return {"stable_baseline":plan.get("stable_baseline"),"rc_baseline":plan.get("rc_baseline"),
            "candidate_source":plan.get("candidate_source"),
            "comparisons":{role:None if e is None else {k:e.get(k) for k in keys}
                           for role,e in comparisons(plan).items()}}


def validate_origin(origin,reviews,audit,result,run_id):
    policy.require(isinstance(origin,dict) and origin.get("format")==2
                   and set(origin)=={"format","run_id","attempt","artifact_id","archive_sha256",
                                     "packet_sha256","actor","decisions","capture_only"}
                   and all(type(origin.get(k)) is int and origin[k]>0 for k in ("run_id","attempt","artifact_id"))
                   and origin["run_id"]!=run_id
                   and all(isinstance(origin.get(k),str) and policy.DIGEST.fullmatch(origin[k])
                           for k in ("archive_sha256","packet_sha256"))
                   and isinstance(origin.get("actor"),str) and origin["actor"]
                   and type(origin.get("capture_only")) is bool,
                   "invalid retained review origin")
    choices=origin["decisions"]
    policy.require(isinstance(choices,dict) and choices and set(choices)<={"stable","rc"},
                   "invalid retained comparison decisions")
    policy.require(comparison_identity(audit)==comparison_identity(result),
                   "authenticated review comparison changed; obtain current capture")
    evidence=comparisons(result)
    distinct_baselines(evidence)
    expected={}
    for role,choice in choices.items():
        policy.require(isinstance(choice,dict) and set(choice)=={"decision","reason"}
                       and choice["decision"] in DECISIONS and valid_reason(choice["reason"]),
                       "invalid retained comparison decision")
        e=evidence[role]
        policy.require(e and e.get("policy")=="EXPLICIT_SOURCE_BOUND_REVIEW_V1",
                       "reviewed comparison missing in authenticated plan")
        review=review_for(e,choice,origin,origin["actor"])
        source=review["baseline_source"]
        policy.require(source not in expected and e.get("review_sha256")==policy.fingerprint(review),
                       "reviewed comparison digest mismatch")
        expected[source]=review
    policy.require(expected==reviews,"internal review map does not match retained decisions")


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
            if role in ("unresolved-runtime-or-packaging-input","product-or-packaging-input"):
                for path in paths[:30]:
                    lines.append("  - "+repr(path))
                if len(paths)>30:
                    lines.append("  - Additional paths in capture artifact.")
        modes=evidence.get("mode_changes",[])
        if modes:
            lines.append(f"- Regular executable-bit changes: {len(modes)} (not a compatibility verdict)")
            for item in modes[:30]:
                lines.append("  - "+repr(item["path"])+f": {item['old_mode']} -> {item['new_mode']}")
        if evidence.get("policy")=="BOXWEAVE_AUTO_CLASSIFICATION_V2":
            lines.append("- Version selection only; behavioral, installation and additional product-gate review remain separate.")
        differences=plan.get("contract_changes",[]) if key=="decision_evidence" else value.get("differences",[])
        if differences:
            lines.append(f"- Observable catalog changes: {len(differences)}")
            for d in differences[:30]:
                lines.append("  - "+repr(d["collection"]+" / "+d["identity"]+" / "+d["change"]))
    return "\n".join(lines)+"\n\n"
