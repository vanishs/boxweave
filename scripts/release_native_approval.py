"""Native Environment authorization for an exact immutable publication packet.

No write credential is needed to prepare or verify a packet. GitHub approval
history is run-scoped, not attempt-scoped: native authorization is deliberately
limited to fresh dispatch attempt 1. The protected publication Environment
supports explicit unattended publication with a distinct core-only receipt.
Existing reviewer rules and historical receipts retain their original checks.
"""
from datetime import datetime, timezone
from dataclasses import dataclass
from release_repository import PRODUCTION, Repository
from pathlib import Path
import argparse
import os
import re
import tempfile

import release_artifact_fetch as fetch
import release_candidate as candidate
import release_intent as intents
import release_publication as publication
import release_version_plan as policy
from release_build_claim import validate
from release_intent_http import Transport
from release_intent_remote_store import RemoteStore
from release_plan import load_json, Github
from release_evidence_reuse import original_report
from release_review_packet import packet as review_packet

ENVIRONMENT="boxweave-release-publication"
AUTO_ENVIRONMENT="boxweave-release-preparation"
BUTTON_ATTESTATION="GITHUB_ENVIRONMENT_APPROVAL_OF_EXACT_PACKET"
RC_POLICY="RC_REVIEWED_DELTA_V1"
WORKFLOW=".github/workflows/v1-release-orchestration.yml"
PACKET_JOB="prepare-exact-publication-review"
PACKET_STEP="Prepare immutable publication review packet"
UPLOAD_STEP="Retain immutable publication review packet"
PUBLISH_JOB="protected-exact-candidate-publication"
PREFIX="Reviewed applicable additional gates and limitations:"
MAX_PACKET=512*1024
SCOPE=["Applicable additional product gates and behavioral delta",
       "Separate public WAN C04 evidence or reviewed applicability",
       "Arm64 lifecycle scope and release limitations",
       "Exact candidate publication authorization"]

@dataclass(frozen=True)
class ReadScope:
    repository: Repository
    workflow: str
    environment: str

PRODUCTION_READ=ReadScope(PRODUCTION,WORKFLOW,ENVIRONMENT)
# Only the separate lab probe uses this read scope. No production publisher,
# journal, or preparation route takes a configurable repository or scope.
LAB_PROBE_READ=ReadScope(Repository("vanishs/boxweave-release-lab",1482746081,True),
                         ".github/workflows/pr225-native-approval-probe.yml","pr225-native-approval-probe")

def require_read_scope(scope,api=None):
    policy.require(scope in (PRODUCTION_READ,LAB_PROBE_READ),"unrecognized approval read scope")
    if api is not None:
        repository=getattr(api,"repository",None)
        if scope==LAB_PROBE_READ or isinstance(repository,Repository):
            policy.require(repository==scope.repository,"approval Actions repository mismatch")

def invocation(env,*,scope=PRODUCTION_READ):
    require_read_scope(scope)
    run_id=env.get("GITHUB_RUN_ID","")
    dispatch=env.get("GITHUB_SHA","")
    policy.require(env.get("GITHUB_ACTIONS")=="true"
                   and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
                   and env.get("GITHUB_REPOSITORY")==scope.repository.name
                   and env.get("GITHUB_REF")=="refs/heads/v1"
                   and env.get("GITHUB_REF_PROTECTED")=="true"
                   and env.get("GITHUB_WORKFLOW_REF")==scope.repository.name+"/"+scope.workflow+"@refs/heads/v1"
                   and env.get("GITHUB_WORKFLOW_SHA")==dispatch
                   and isinstance(dispatch,str) and policy.SHA.fullmatch(dispatch)
                   and re.fullmatch(r"[1-9][0-9]*",run_id)
                   and env.get("GITHUB_RUN_ATTEMPT")=="1",
                   "native approval requires fresh protected dispatch attempt 1")
    return int(run_id),dispatch

def observe_run(api,env,*,scope=PRODUCTION_READ):
    require_read_scope(scope,api)
    run_id,dispatch=invocation(env,scope=scope)
    run=api.get("actions/runs/"+str(run_id))
    policy.require(run.get("id")==run_id and run.get("run_attempt")==1
                   and run.get("head_sha")==dispatch and run.get("event")=="workflow_dispatch"
                   and run.get("head_branch")=="v1"
                   and run.get("path","").split("@",1)[0]==scope.workflow
                   and run.get("repository",{}).get("id")==scope.repository.id
                   and run.get("head_repository",{}).get("id")==scope.repository.id
                   and candidate.positive(run.get("workflow_id"))
                   and run.get("status") in ("in_progress","waiting","pending","requested"),
                   "native approval run identity or freshness changed")
    return run

CORE_POLICY="PROTECTED_NATIVE_CORE_V1"

def environment(api,*,scope=PRODUCTION_READ,allow_core=False):
    require_read_scope(scope,api)
    value=api.get("environments/"+scope.environment)
    policy.require(value.get("name")==scope.environment and candidate.positive(value.get("id")),
                   "publication environment identity missing")
    branch=value.get("deployment_branch_policy",{})
    policy.require(isinstance(branch,dict) and branch.get("protected_branches") is True
                   and branch.get("custom_branch_policies") is False,
                   "publication environment must restrict deployment to protected branches")
    rules=value.get("protection_rules")
    policy.require(isinstance(rules,list),"publication environment protection unavailable")
    reviewers=[r for r in rules if r.get("type")=="required_reviewers"]
    if allow_core and scope==PRODUCTION_READ and rules==[]:
        return {"id":value["id"],"name":scope.environment,"policy":CORE_POLICY,
                "protection_sha256":policy.fingerprint(rules),
                "branch_policy_sha256":policy.fingerprint(branch)}
    policy.require(len(reviewers)==1,"native publication requires required reviewers")
    rule=reviewers[0]
    entries=rule.get("reviewers")
    policy.require(candidate.positive(rule.get("id")) and type(rule.get("prevent_self_review")) is bool
                   and isinstance(entries,list) and 0<len(entries)<=6,
                   "invalid publication reviewer configuration")
    # User-only reviewer membership is verifiable without organization or
    # administrative permissions. Unknown Team membership fails closed.
    users=[]
    for entry in entries:
        user=entry.get("reviewer",{})
        policy.require(entry.get("type")=="User" and candidate.positive(user.get("id"))
                       and user.get("type")=="User","native publication requires explicit user reviewers")
        users.append(user["id"])
    policy.require(len(users)==len(set(users)),"duplicate publication reviewers")
    return {"id":value["id"],"name":scope.environment,"rule_id":rule["id"],"reviewer_ids":sorted(users),
            "prevent_self_review":rule["prevent_self_review"],
            "protection_sha256":policy.fingerprint(rules),
            "branch_policy_sha256":policy.fingerprint(branch)}

def automatic_environment(api):
    require_read_scope(PRODUCTION_READ,api)
    value=api.get("environments/"+AUTO_ENVIRONMENT)
    policy.require(value.get("name")==AUTO_ENVIRONMENT and candidate.positive(value.get("id")),
                   "automatic RC environment identity missing")
    branch=value.get("deployment_branch_policy",{})
    rules=value.get("protection_rules")
    policy.require(branch.get("protected_branches") is True and branch.get("custom_branch_policies") is False
                   and isinstance(rules,list) and all(r.get("type")!="required_reviewers" for r in rules),
                   "automatic RC environment policy not established")
    return {"id":value["id"],"name":AUTO_ENVIRONMENT,
            "protection_sha256":policy.fingerprint(rules),"branch_policy_sha256":policy.fingerprint(branch)}


def rc_applicability(row,root):
    """Positive proof of a narrow delta, not a general RC waiver.

    The current protected controller checks the actual stable-to-candidate tree.
    Do not trust the human version classification as evidence of applicability.
    Unknown runtime, packaging, acceptance-test or contract changes need review.
    """
    from release_auto_review import CONTROLLER_ONLY, raw_delta, regular, installer_message_change, reviewed_delivery_delta
    import subprocess
    plan=row["plan"]
    _,rc=policy.parse_tag(plan["tag"])
    baseline=plan.get("stable_baseline") or {}
    base=baseline.get("source","")
    source=row["merged_source"]
    fingerprint=plan.get("baseline_fingerprint","")
    if (not rc or plan.get("contract_changes")!=[] or not policy.DIGEST.fullmatch(fingerprint)
            or fingerprint!=plan.get("candidate_fingerprint") or not policy.SHA.fullmatch(base)):
        return None
    if subprocess.run(["git","-C",str(root),"merge-base","--is-ancestor",base,source],
                      capture_output=True,timeout=30).returncode!=0:
        return None
    paths=policy.git(root,"diff","--name-only","--no-renames","-z",base,source,"--").decode().split("\0")[:-1]
    if len(paths)>500:
        return None
    rows=raw_delta(root,{"baseline_source":base,"candidate_source":source},paths)
    decisions=[]
    for item in rows:
        path=item["path"]
        if not regular(item):
            return None
        if path=="VERSION":
            if item["status"]!="M" or policy.git(root,"cat-file","blob",item["new_blob"])!=(plan["tag"].split("-rc.")[0][1:]+"\n").encode():
                return None
            role="exact-version"
        elif path=="V1_PUBLISHED_RELEASE":
            if item["status"]!="M" or policy.git(root,"cat-file","blob",item["new_blob"])!=(baseline["tag"]+"\n").encode():
                return None
            role="exact-stable-selector"
        elif (path in CONTROLLER_ONLY and item["status"] in ("A","M")) or reviewed_delivery_delta(item):
            role="reviewed-release-controller"
        elif path in ("README.md","CONTRIBUTING.md","CURRENT_STABLE_RELEASE.md","AGENTS.md") or (
                path.startswith(("docs/","dev/")) and path.endswith((".md",".rst",".mdx",".markdown"))):
            role="documentation"
        elif re.fullmatch(r"scripts/test_release_[^/]+\.py",path) and item["status"] in ("A","M"):
            role="release-controller-regression"
        elif path=="install.sh" and installer_message_change(root,item):
            role="reviewed-installer-diagnostic"
        else:
            return None
        decisions.append({"path":path,"role":role})
    return {"policy":RC_POLICY,"source":source,"baseline_source":base,
            "catalog_sha256":fingerprint,"delta_sha256":policy.fingerprint(rows),
            "decisions_sha256":policy.fingerprint(decisions),
            "additional_gate_scope":"NO_ADDITIONAL_PRODUCT_GATE_INPUT_CHANGE",
            "limitations":["ARM64_LIFECYCLE_NOT_RUN","PUBLIC_WAN_SEPARATE_NOT_INFERRED"]}


def publication_route(row,root,*,lightweight_auto=False):
    from release_rc_distribution import enabled,auto_decision
    if enabled(row):
        if row["state"]!="SOURCE_READY":
            proof=row["publication"]["approval"]["native_review"]
            if proof["format"]!=4:
                return None
            policy.require(lightweight_auto,"original automatic lightweight RC route disabled")
            decision=auto_decision(row)
            policy.require(proof["rc_policy"]==decision,"original lightweight RC policy changed")
            return decision
        return auto_decision(row) if lightweight_auto else None
    # Do not convert an original partial manual/legacy capsule to automation.
    if row["state"]!="SOURCE_READY":
        original=row["publication"]["approval"].get("native_review",{})
        if original.get("format")!=3:
            return None
    decision=rc_applicability(row,root)
    if row["state"]=="PUBLISHING":
        policy.require(decision is not None and decision==original["rc_policy"],
                       "original automatic RC applicability no longer established")
    return decision


def route_environment(api,decision,env,lightweight):
    if decision is not None:
        return automatic_environment(api)
    return environment(api,allow_core=not lightweight and env.get("BOXWEAVE_RELEASE_AUTO_CORE")=="true")


def history(api,run_id,config,*,scope=PRODUCTION_READ):
    require_read_scope(scope,api)
    name=config["name"]
    policy.require(name==scope.environment or (scope==PRODUCTION_READ and name==AUTO_ENVIRONMENT),
                   "approval environment scope mismatch")
    rows=api.get("actions/runs/"+str(run_id)+"/approvals")
    policy.require(isinstance(rows,list) and len(rows)<=100,"invalid native approval history")
    matches=[]
    for row in rows:
        envs=row.get("environments")
        policy.require(isinstance(envs,list) and bool(envs),"invalid environment approval record")
        matched=[e for e in envs if e.get("id")==config["id"] or e.get("name")==name]
        if matched:
            policy.require(len(matched)==1 and matched[0].get("id")==config["id"]
                           and matched[0].get("name")==name and len(envs)==1,
                           "ambiguous publication environment review")
            matches.append(row)
    return matches

def reviewer(review,config,run,*,scope=PRODUCTION_READ):
    require_read_scope(scope)
    policy.require(config["name"]==scope.environment,"approval environment scope mismatch")
    policy.require(review.get("state")=="approved","publication review denied or not approved")
    user=review.get("user",{})
    policy.require(user.get("type")=="User" and candidate.positive(user.get("id"))
                   and user["id"] in config["reviewer_ids"]
                   and isinstance(user.get("login"),str) and re.fullmatch(r"[A-Za-z0-9-]{1,100}",user["login"]),
                   "publication reviewer not authorized")
    if config["prevent_self_review"]:
        actor=run.get("actor",{}).get("id")
        trigger=run.get("triggering_actor",{}).get("id")
        policy.require(candidate.positive(actor) and candidate.positive(trigger)
                       and user["id"] not in (actor,trigger),"self-review prohibited")
    return user


def attestation(review,config,run,*,scope=PRODUCTION_READ):
    # Historical format-1 and the isolated original probe remain unchanged.
    user=reviewer(review,config,run,scope=scope)
    comment=review.get("comment")
    policy.require(isinstance(comment,str) and len(comment)<=4000 and comment.startswith(PREFIX)
                   and not any(ord(c)<32 for c in comment),
                   "explicit additional gate attestation required")
    links=comment[len(PREFIX):].split()
    policy.require(0<len(links)<=20 and len(links)==len(set(links))
                   and all(re.fullmatch(r"https://github\.com/"+re.escape(scope.repository.name)+r"/(?:actions/runs/[1-9][0-9]*|pull/[1-9][0-9]*|issues/[1-9][0-9]*|blob/[0-9a-f]{40}/[^?#\s]+|commit/[0-9a-f]{40})",x)
                           and len(x)<=500 for x in links),
                   "attestation must reference reviewed repository evidence")
    return {"reviewer_id":user["id"],"reviewer_login":user["login"],
            "attestation":comment,"review_sha256":policy.fingerprint(review),"evidence":links}

def button_approval(review,config,run):
    user=reviewer(review,config,run)
    # Free-form comments are optional, not credentials or gate evidence.
    # Retain the exact API review digest, not arbitrary comment text.
    return {"reviewer_id":user["id"],"reviewer_login":user["login"],
            "attestation":BUTTON_ATTESTATION,"review_sha256":policy.fingerprint(review),
            "evidence":["https://github.com/vanishs/boxweave/actions/runs/"+str(run["id"])]}


def key_for(env):
    resume=env.get("BW_PUBLICATION_RESUME","")
    if resume:
        policy.require(policy.DIGEST.fullmatch(resume),"invalid original publication identity")
        return resume
    return validate(load_json(env["BW_BUILD_CLAIM"]))["intent_id"]

def identity(row):
    intents.validate_intent(row)
    claim=validate(row["candidate_build"])
    policy.require(row["state"] in ("SOURCE_READY","PUBLISHING","PUBLISHED")
                   and policy.DIGEST.fullmatch(row.get("candidate_seal_sha256","")),
                   "original candidate not sealed for review")
    return {"intent_id":row["intent_id"],"plan_sha256":row["plan_sha256"],
            "source":row["merged_source"],"tag":claim["tag"],
            "claim_sha256":policy.fingerprint(claim),"candidate_seal_sha256":row["candidate_seal_sha256"],
            "revision":row["revision"],"row_sha256":policy.fingerprint(row)}

def review_context(row):
    plan=row["plan"]
    return {"classification":plan.get("classification"),"reason":plan.get("reason"),
            "stable_baseline":plan.get("stable_baseline"),"rc_baseline":plan.get("rc_baseline"),
            "paths_sha256":plan.get("paths_sha256"),
            "contract_changes":plan.get("contract_changes",[]),
            "compatibility":plan.get("compatibility")}

def acceptance_identity(row,env):
    from release_rc_distribution import enabled
    if row["state"]!="SOURCE_READY":
        approval=publication.validate_capsule(row)["approval"]
        return (approval["acceptance_run_id"],approval["acceptance_attempt"],approval["acceptance_dispatch_source"])
    if enabled(row):
        claim=row["candidate_build"]
        return claim["run_id"],claim["attempt"],claim["dispatch_source"]
    from release_acceptance_reference import current_reference,validate_reference
    ref=current_reference(row)
    if ref is not None:
        from release_native_recovery import invocation_tuple
        validate_reference(row,ref)
        return invocation_tuple(ref["producer"])
    if not env.get("BW_PUBLICATION_RESUME"):
        run,dispatch=invocation(env)
        return run,1,dispatch
    claim=row["candidate_build"]
    # Do not select a different run/attempt by searching for a convenient PASS.
    # Older candidates whose acceptance occurred in a different invocation
    # still use the exact legacy approval route.
    return claim["run_id"],claim["attempt"],claim["dispatch_source"]

def source_context(root,row,env,reader):
    from release_rc_distribution import enabled,controller_context
    if enabled(row):
        return controller_context(root,row,env,reader)
    from release_controller_recovery import delta,head,independent_advance,verify_resume_controller,ordinary_recovery,historical_delta
    controller=head(root)
    if ordinary_recovery(env):
        verify_resume_controller(root,reader,env)
        changes=historical_delta(root,row,controller)
    elif env.get("BW_PUBLICATION_RESUME"):
        verify_resume_controller(root,reader,env)
        changes=delta(root,row["merged_source"],controller)
    else:
        policy.require(controller==row["merged_source"],"prepared controller source changed")
        independent_advance(root,controller,reader.protected_head())
        changes=[]
    return {"controller":controller,"controller_delta_sha256":policy.fingerprint(changes)}

def make_packet(row,root,env,api,reader):
    policy.require(env.get("GITHUB_JOB")=="publication-review",
                   "not native read-only review job")
    run=observe_run(api,env)
    from release_rc_distribution import enabled,SCOPE as RC_SCOPE,review_report
    lightweight=enabled(row)
    decision=publication_route(row,root,lightweight_auto=env.get("BOXWEAVE_RELEASE_LIGHTWEIGHT_RC_AUTOMATIC")=="true")
    config=route_environment(api,decision,env,lightweight)
    policy.require(history(api,run["id"],config)==[],"publication review already exists; use new dispatch")
    bound=identity(row)
    controller=source_context(root,row,env,reader)
    from release_controller_recovery import ordinary_recovery,verify_prepared_controller
    if ordinary_recovery(env):
        verify_prepared_controller(root,row,reader,api,env)
    review_kind="publication"
    public=publication.original_release(reader,row,publication.validate_capsule(row)) if row["state"]!="SOURCE_READY" else None
    if public is not None and public.get("draft") is False:
        value=publication.validate_capsule(row)
        review_kind="public-reconciliation-only"
        acceptance={"acceptance_sha256":value["acceptance_sha256"],
                    "acceptance_run_id":value["approval"]["acceptance_run_id"],
                    "acceptance_attempt":value["approval"]["acceptance_attempt"],
                    "acceptance_dispatch_source":value["approval"]["acceptance_dispatch_source"]}
        coverage={"scope":"Existing public result; no new publication effects"}
    else:
        policy.require(row["state"]!="PUBLISHED","recorded published release not established")
        native_run,native_attempt,native_source=acceptance_identity(row,env)
        if lightweight:
            report=review_report(api,row,root,reader,env)
        elif row.get("acceptance_refs"):
            from contextlib import nullcontext
            from release_acceptance_reference import current_reference
            from release_controller_recovery import candidate_data
            from release_evidence_reuse import exact_report
            context=(candidate_data(root,row,reader,api,env)
                     if ordinary_recovery(env) or env.get("BW_PUBLICATION_RESUME") else nullcontext((root,None)))
            with context as (data,_),tempfile.TemporaryDirectory(prefix="boxweave-review-bound-") as tmp:
                report=exact_report(api,row["candidate_build"],data,Path(tmp)/"assets",
                                    native_run,native_attempt,native_source,
                                    bound_digest=row["candidate_seal_sha256"],reference=current_reference(row))
        elif env.get("BW_PUBLICATION_RESUME"):
            report=original_report(api,row["candidate_build"],native_run,native_attempt,native_source,
                                   allow_reconstruction=True)
            if report is None:
                # Fresh protected controller, old checkout as immutable data.
                # Independently reacquire package, both arch origins, every
                # original lane ZIP and original exact quality check. The
                # durable original seal allows metadata-only arch readback.
                from release_controller_recovery import candidate_data
                from release_evidence_reuse import exact_report
                with candidate_data(root,row,reader,api,env) as (data,_), tempfile.TemporaryDirectory(prefix="boxweave-reconstruct-review-") as tmp:
                    report=exact_report(api,row["candidate_build"],data,Path(tmp)/"assets",
                                        native_run,native_attempt,native_source,allow_reconstruction=True,
                                        bound_digest=row.get("candidate_seal_sha256"))
        else:
            report=original_report(api,row["candidate_build"],native_run,native_attempt,native_source)
        publication.checked_report(row,report)
        if lightweight:
            acceptance={"acceptance_sha256":policy.fingerprint(report),
                        "acceptance_run_id":native_run,"acceptance_attempt":native_attempt,
                        "acceptance_dispatch_source":native_source}
        else:
            review=review_packet(report)
            acceptance={k:review["approval_template"][k] for k in
                        ("acceptance_sha256","acceptance_run_id","acceptance_attempt","acceptance_dispatch_source")}
        policy.require((native_run,native_attempt,native_source)==
                       (acceptance["acceptance_run_id"],acceptance["acceptance_attempt"],acceptance["acceptance_dispatch_source"]),
                       "original acceptance invocation changed")
        if row["state"]=="PUBLISHING":
            policy.require(acceptance["acceptance_sha256"]==row["publication"]["acceptance_sha256"],
                           "original publication acceptance changed")
        coverage=report["coverage"]
    return {"format":1,"scope":("EXACT_RC_DISTRIBUTION_REVIEW_NOT_AUTHORIZATION" if lightweight
                              else "EXACT_NATIVE_PUBLICATION_REVIEW_NOT_AUTHORIZATION"),
            "kind":review_kind,"run_id":run["id"],"attempt":1,"dispatch_source":run["head_sha"],
            "repository_id":candidate.REPO_ID,"workflow_id":run["workflow_id"],
            **bound,**controller,**acceptance,"environment":config,"coverage":coverage,
            "review_context":review_context(row),"review_required":[] if config.get("policy")==CORE_POLICY else RC_SCOPE if lightweight else SCOPE,
            "rc_applicability":decision,"publication_authorized":False}

def load_packet(api,env,*,scope=PRODUCTION_READ):
    require_read_scope(scope,api)
    run=observe_run(api,env,scope=scope)
    run_id=run["id"]
    jobs=fetch.inventory(api,f"actions/runs/{run_id}/attempts/1/jobs?per_page=100","jobs")
    matching=[j for j in jobs if j.get("name")==PACKET_JOB]
    pub=[j for j in jobs if j.get("name")==PUBLISH_JOB]
    policy.require(len(matching)==1 and len(pub)==1,"native review job identity ambiguous")
    job=matching[0];pub=pub[0]
    policy.require(job.get("status")=="completed" and job.get("conclusion")=="success"
                   and pub.get("run_id")==run_id and pub.get("run_attempt")==1
                   and pub.get("head_sha")==run["head_sha"] and pub.get("status")=="in_progress"
                   and candidate.timestamp(job.get("completed_at"))<=candidate.timestamp(pub.get("started_at")),
                   "publication did not follow successful review packet job")
    for step in (PACKET_STEP,UPLOAD_STEP):
        policy.require(sum(x.get("name")==step and x.get("status")=="completed" and x.get("conclusion")=="success"
                           for x in job.get("steps",[]))==1,"review packet job steps unverified")
    name=f"prepared-publication-review-{run_id}-1"
    arts=fetch.inventory(api,f"actions/runs/{run_id}/artifacts?per_page=100","artifacts")
    selected=[a for a in arts if a.get("name")==name]
    policy.require(len(selected)==1,"missing or ambiguous native publication review packet")
    meta=api.get("actions/artifacts/"+fetch.positive_id(selected[0]["id"]))
    policy.require(all(meta.get(k)==selected[0].get(k) for k in
                       ("id","name","digest","size_in_bytes","created_at","expires_at","expired","workflow_run")),
                   "native review packet metadata drift")
    original=candidate.archive_identity(meta,run,1,job,run["head_sha"],datetime.now(timezone.utc),
                                        max_archive=MAX_PACKET,repository=scope.repository)
    with tempfile.TemporaryDirectory(prefix="boxweave-native-review-") as tmp:
        root=Path(tmp);archive=root/"packet.zip"
        api.archive(original["artifact_id"],archive)
        fetch.extract_verified(archive,original,root/"data","",names={"publication-review.json":MAX_PACKET})
        result=load_json((root/"data/publication-review.json").read_bytes())
    return result,original,run

def reviewed_attestation(api,run,config,*,scope=PRODUCTION_READ):
    reviews=history(api,run["id"],config,scope=scope)
    policy.require(len(reviews)==1,"missing or ambiguous native publication approval")
    return attestation(reviews[0],config,run,scope=scope)

def verify_packet(api,row,root,env,reader):
    policy.require(env.get("GITHUB_JOB")=="publish-prepared",
                   "not native protected publication job")
    from release_rc_distribution import enabled,SCOPE as RC_SCOPE,POLICY as LIGHTWEIGHT_POLICY
    lightweight=enabled(row)
    packet,original,run=load_packet(api,env)
    decision=publication_route(row,root,lightweight_auto=env.get("BOXWEAVE_RELEASE_LIGHTWEIGHT_RC_AUTOMATIC")=="true")
    config=route_environment(api,decision,env,lightweight)
    policy.require(env.get("BW_PUBLICATION_ENVIRONMENT")==config["name"],
                   "publication environment routing changed")
    policy.require(isinstance(packet,dict) and packet.get("format")==1
                   and packet.get("scope")==("EXACT_RC_DISTRIBUTION_REVIEW_NOT_AUTHORIZATION" if lightweight else "EXACT_NATIVE_PUBLICATION_REVIEW_NOT_AUTHORIZATION")
                   and packet.get("publication_authorized") is False
                   and packet.get("run_id")==run["id"] and packet.get("attempt")==1
                   and packet.get("dispatch_source")==run["head_sha"]
                   and packet.get("repository_id")==candidate.REPO_ID
                   and packet.get("workflow_id")==run["workflow_id"]
                   and packet.get("environment")==config and packet.get("review_required")== ([] if config.get("policy")==CORE_POLICY else RC_SCOPE if lightweight else SCOPE)
                   and "rc_applicability" in packet and packet["rc_applicability"]==decision
                   and packet.get("review_context")==review_context(row)
                   and packet.get("kind") in ("publication","public-reconciliation-only")
                   and all(packet.get(k)==v for k,v in identity(row).items())
                   and all(packet.get(k)==v for k,v in source_context(root,row,env,reader).items()),
                   "native publication review packet changed")
    common={**identity(row),"acceptance_sha256":packet["acceptance_sha256"],
           "run_id":run["id"],"attempt":1,"dispatch_source":run["head_sha"],
           "controller":packet["controller"],"packet_sha256":policy.fingerprint(packet),
           "artifact_id":original["artifact_id"],"archive_sha256":original["archive_sha256"],
           "environment_id":config["id"]}
    def authorization(current):
        observed=history(api,current["id"],config)
        if decision is not None:
            policy.require(not observed,"unexpected automatic RC approval history")
            return {"format":4 if lightweight else 3,"rc_policy":decision,"policy_sha256":policy.fingerprint(decision)}
        if config.get("policy")==CORE_POLICY:
            policy.require(not observed,"unexpected core publication review")
            return {"format":5,"policy":CORE_POLICY}
        policy.require(len(observed)==1,"missing or ambiguous native publication approval")
        human=button_approval(observed[0],config,current)
        return {"format":2,"reviewer_id":human["reviewer_id"],"review_sha256":human["review_sha256"],
                "attestation":human["attestation"],"reviewer_login":human["reviewer_login"]}
    auth=authorization(run)
    proof={**common,**{k:v for k,v in auth.items() if k!="reviewer_login"}}
    def recheck():
        latest=observe_run(api,env)
        policy.require(route_environment(api,decision,env,lightweight)==config,"publication environment protection changed")
        policy.require(authorization(latest)==auth,"native publication approval changed")
    if packet["kind"]=="public-reconciliation-only":
        value=publication.validate_capsule(row)
        policy.require(packet["acceptance_sha256"]==value["acceptance_sha256"],
                       "public reconciliation acceptance identity changed")
        visible=reader.find_release(packet["tag"])
        policy.require(row["state"] in ("PUBLISHING","PUBLISHED") and visible is not None
                       and visible.get("draft") is False,"public reconciliation packet cannot authorize new effects")
        return None,proof,recheck
    native_run,native_attempt,native_source=acceptance_identity(row,env)
    policy.require((packet["acceptance_run_id"],packet["acceptance_attempt"],packet["acceptance_dispatch_source"])==
                   (native_run,native_attempt,native_source)
                   and policy.DIGEST.fullmatch(packet["acceptance_sha256"]),"native acceptance packet identity changed")
    approval={k:packet[k] for k in ("intent_id","plan_sha256","acceptance_sha256","acceptance_run_id",
                                   "acceptance_attempt","acceptance_dispatch_source")}
    approval.update(additional_gates_verified=not lightweight and auth["format"]!=5,
                    approved_by=auth.get("reviewer_login",auth.get("policy",LIGHTWEIGHT_POLICY if lightweight else RC_POLICY)),
                    evidence=["https://github.com/vanishs/boxweave/actions/runs/"+str(run["id"])],
                    native_review=proof)
    if lightweight:
        approval["distribution_only_verified"]=True
    from release_acceptance_reference import require_approval
    require_approval(row,approval)
    # For partial native publication the immutable capsule remains original.
    # A new authorized packet/approval is retained as a separate journal fact.
    if row["state"]=="PUBLISHING":
        stored=publication.validate_capsule(row)["approval"]
        policy.require("native_review" in stored
                       and all(stored.get(k)==approval[k] for k in ("intent_id","plan_sha256","acceptance_sha256",
                               "acceptance_run_id","acceptance_attempt","acceptance_dispatch_source")),
                       "native approval cannot replace original legacy or different capsule")
        prior_format=stored["native_review"].get("format")
        policy.require((prior_format==5)==(auth["format"]==5),"core authorization route changed")
        policy.require((prior_format==(4 if lightweight else 3))==(decision is not None),
                       "original publication authorization route changed")
        return stored,proof,recheck
    return approval,proof,recheck

def validate_proof(proof):
    common={"format","intent_id","plan_sha256","source","tag","claim_sha256","candidate_seal_sha256",
            "revision","row_sha256","acceptance_sha256","run_id","attempt","dispatch_source",
            "controller","packet_sha256","artifact_id","archive_sha256","environment_id"}
    policy.require(isinstance(proof,dict) and type(proof.get("format")) is int
                   and proof["format"] in (1,2,3,4,5),"invalid native approval receipt")
    auto=proof["format"] in (3,4)
    extra={"policy"} if proof["format"]==5 else {"rc_policy","policy_sha256"} if auto else {"reviewer_id","review_sha256","attestation"}
    policy.require(set(proof)==common|extra and type(proof["attempt"]) is int and proof["attempt"]==1
                   and all(candidate.positive(proof[k]) for k in ("run_id","artifact_id","environment_id"))
                   and type(proof["revision"]) is int and proof["revision"]>=0
                   and all(isinstance(proof[k],str) and policy.SHA.fullmatch(proof[k]) for k in ("dispatch_source","controller","source"))
                   and all(isinstance(proof[k],str) and policy.DIGEST.fullmatch(proof[k]) for k in (
                        "packet_sha256","archive_sha256","intent_id","plan_sha256",
                        "claim_sha256","candidate_seal_sha256","row_sha256","acceptance_sha256")),
                   "invalid native approval receipt")
    _,rc=policy.parse_tag(proof["tag"])
    if proof["format"]==5:
        policy.require(proof["policy"]==CORE_POLICY,"invalid protected core policy")
    elif proof["format"]==4:
        from release_rc_distribution import POLICY
        decision=proof["rc_policy"]
        policy.require(bool(rc) and isinstance(decision,dict)
                       and set(decision)=={"policy","source","origin_sha256","claim_sha256","seal_sha256","limitations"}
                       and decision["policy"]==POLICY and decision["source"]==proof["source"]
                       and all(policy.DIGEST.fullmatch(decision[k]) for k in ("origin_sha256","claim_sha256","seal_sha256"))
                       and decision["claim_sha256"]==proof["claim_sha256"]
                       and decision["seal_sha256"]==proof["candidate_seal_sha256"]
                       and proof["policy_sha256"]==policy.fingerprint(decision),
                       "invalid lightweight RC authorization receipt")
    elif auto:
        decision=proof["rc_policy"]
        policy.require(bool(rc) and isinstance(decision,dict)
                       and set(decision)=={"policy","source","baseline_source","catalog_sha256","delta_sha256",
                                          "decisions_sha256","additional_gate_scope","limitations"}
                       and decision["policy"]==RC_POLICY and decision["source"]==proof["source"]
                       and policy.SHA.fullmatch(decision["baseline_source"])
                       and all(policy.DIGEST.fullmatch(decision[k]) for k in ("catalog_sha256","delta_sha256","decisions_sha256"))
                       and decision["additional_gate_scope"]=="NO_ADDITIONAL_PRODUCT_GATE_INPUT_CHANGE"
                       and decision["limitations"]==["ARM64_LIFECYCLE_NOT_RUN","PUBLIC_WAN_SEPARATE_NOT_INFERRED"]
                       and proof["policy_sha256"]==policy.fingerprint(decision),"invalid automatic RC authorization receipt")
    else:
        policy.require(candidate.positive(proof["reviewer_id"]) and policy.DIGEST.fullmatch(proof["review_sha256"])
                       and isinstance(proof["attestation"],str)
                       and (proof["attestation"].startswith(PREFIX) and len(proof["attestation"])<=4000
                            if proof["format"]==1 else proof["attestation"]==BUTTON_ATTESTATION),
                       "invalid native approval receipt")


def validate_bound_proof(row,proof,value):
    # Called during journal replay: identity fields are checked directly to
    # avoid recursively validating the history through identity().
    validate_proof(proof)
    expected={"intent_id":row["intent_id"],"plan_sha256":row["plan_sha256"],
              "source":row["merged_source"],"tag":row["plan"]["tag"],
              "claim_sha256":policy.fingerprint(row["candidate_build"]),
              "candidate_seal_sha256":row["candidate_seal_sha256"],
              "revision":row["revision"],"row_sha256":policy.fingerprint(row),
              "acceptance_sha256":value["acceptance_sha256"]}
    policy.require(all(proof.get(k)==v for k,v in expected.items()),
                   "native approval receipt does not bind original transaction")
    policy.require(proof["candidate_seal_sha256"]==value["seal_sha256"],
                   "native approval receipt seal changed")
    from release_rc_distribution import enabled,auto_decision
    if enabled(row):
        policy.require(proof["format"] in (2,4),"legacy native approval cannot authorize lightweight RC")
        if proof["format"]==4:
            policy.require(proof["rc_policy"]==auto_decision(row),"lightweight RC approval does not bind plan")
    else:
        policy.require(proof["format"]!=4,"lightweight RC approval cannot qualify Stable")
    if proof["format"]==3:
        plan=row["plan"];decision=proof["rc_policy"]
        policy.require(decision["baseline_source"]==plan["stable_baseline"]["source"]
                       and decision["catalog_sha256"]==plan.get("baseline_fingerprint")
                       and decision["catalog_sha256"]==plan.get("candidate_fingerprint")
                       and plan.get("contract_changes")==[],"automatic RC policy does not bind plan")

def recorded_resume(row,root,env,api,reader):
    """A fresh protected resume of an already PUBLISHED receipt needs only
    the existing metadata closeout environment, not publication approval.
    No SOURCE_READY/PUBLISHING record is eligible for this read-only route.
    """
    if not env.get("BW_PUBLICATION_RESUME") or row["state"]!="PUBLISHED":
        return None
    policy.require(env["BW_PUBLICATION_RESUME"]==row["intent_id"]
                   and env.get("GITHUB_JOB")=="publication-review"
                   and env.get("BW_CHANNEL",row["plan"]["channel"])==row["plan"]["channel"],
                   "recorded resume identity differs")
    observe_run(api,env)
    from release_controller_recovery import verify_resume_controller
    verify_resume_controller(root,reader,env)
    receipt=publication.verify_recorded_publication(reader,row)
    from release_closeout import pending
    return {"scope":"RECORDED_PUBLICATION_NO_NEW_AUTHORIZATION","receipt":receipt,
            "intent_id":row["intent_id"],"revision":row["revision"],"closeout_only":pending(row),
            "publication_authorized":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args();env=os.environ
    policy.require(not env.get("GH_TOKEN"),"review packet must not receive App write credential")
    token=env["ACTIONS_READ_TOKEN"]
    row=RemoteStore(Transport(token)).get(key_for(env))
    policy.require(row is not None,"original publication intent not found")
    policy.require(env.get("BW_CHANNEL",row["plan"]["channel"])==row["plan"]["channel"],
                   "publication channel differs from original intent")
    from release_publication_http import HTTP,Publisher
    reader=Publisher(HTTP(token),None,None)
    actions=fetch.Actions(token)
    recorded=recorded_resume(row,Path.cwd(),env,actions,reader)
    if recorded is not None:
        with args.output.open("xb") as out:
            out.write(policy.json_bytes(recorded))
        if env.get("GITHUB_OUTPUT"):
            with Path(env["GITHUB_OUTPUT"]).open("a",encoding="utf-8") as out:
                out.write("publication_environment=\n")
                out.write("closeout_only="+str(recorded["closeout_only"]).lower()+"\n")
                out.write("lightweight_rc="+str(row["plan"].get("version_mode")=="rc-tag-only-v1").lower()+"\n")
        from release_status import write_summary
        write_summary({"status":"PUBLISHED_METADATA_PENDING" if recorded["closeout_only"] else "PUBLISHED_METADATA_COMPLETE",
                       "reason":"Original public proof recorded; current authenticated identity verified.",
                       "intent_id":row["intent_id"],"tag":recorded["receipt"]["tag"],
                       "next_action":"Metadata-only protected closeout; no publication effects." if recorded["closeout_only"] else "No further publication action."})
        print("RECORDED_PUBLICATION_RESUME closeout_only="+str(recorded["closeout_only"]).lower(),flush=True)
        return
    result=make_packet(row,Path.cwd(),env,actions,reader)
    with args.output.open("xb") as out:out.write(policy.json_bytes(result))
    if env.get("GITHUB_OUTPUT"):
        with Path(env["GITHUB_OUTPUT"]).open("a",encoding="utf-8") as out:
            out.write("closeout_only=false\n")
            out.write("publication_environment="+result["environment"]["name"]+"\n")
            out.write("lightweight_rc="+("true" if result["scope"]=="EXACT_RC_DISTRIBUTION_REVIEW_NOT_AUTHORIZATION" else "false")+"\n")
    summary=env.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a",encoding="utf-8") as out:
            out.write("## Exact publication review — not authorization\n\n")
            out.write(f"Tag: {result['tag']} | Source: `{result['source']}`\n\n")
            out.write(f"Intent: `{result['intent_id']}`\n\nPlan: `{result['plan_sha256']}`\n\n")
            out.write(f"Seal: `{result['candidate_seal_sha256']}`\n\nAcceptance: `{result['acceptance_sha256']}`\n\n")
            out.write(f"Original acceptance: https://github.com/vanishs/boxweave/actions/runs/{result['acceptance_run_id']} (attempt {result['acceptance_attempt']})\n\n")
            for name,value in sorted(result["coverage"].items()):
                out.write(f"- {name}: {value}\n")
            out.write("\n")
            context=result["review_context"]
            baseline=context.get("stable_baseline")
            if baseline:
                out.write("Exact product delta: https://github.com/vanishs/boxweave/compare/"+baseline["source"]+"..."+result["source"]+"\n\n")
            if result["scope"]=="EXACT_RC_DISTRIBUTION_REVIEW_NOT_AUTHORIZATION":
                out.write("Lightweight RC: distribution proof only; Native lifecycle, full regression and additional product gates were NOT_RUN. ")
                out.write("Explicit protected automatic RC policy selected.\n" if result["rc_applicability"] else
                          "Approve the exact experimental prerelease through the existing publication Environment.\n")
            elif result["environment"].get("policy")==CORE_POLICY:
                out.write("Protected automatic publication after core acceptance. Additional gates are unverified.\n")
            elif result["rc_applicability"] is not None:
                out.write("Automatic RC: exact reviewed delta does not change additional product gate inputs. "
                          "Core acceptance is mandatory; unrun arm64 lifecycle and separate public WAN are not PASS. "
                          "The publisher independently recomputes applicability before any effects.\n")
            else:
                out.write("Review the immutable artifact, original native results and each applicable additional gate/limitation. "
                          "Approve and deploy confirms this exact packet and reviewed limitations. Comment is optional. "
                          "Reject if evidence is missing; no hashes, links or JSON to copy.\n")
    print("PUBLICATION_REVIEW_PACKET_READY",result["tag"],policy.fingerprint(result))

if __name__=="__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    try:main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
        from release_status import emit_failure
        raise SystemExit("PUBLICATION_REVIEW_BLOCKED: "+emit_failure(exc,"publication-review")) from None
