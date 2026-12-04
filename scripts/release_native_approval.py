"""Native Environment authorization for an exact immutable publication packet.

No write credential is needed to prepare or verify a packet. GitHub approval
history is run-scoped, not attempt-scoped: native authorization is deliberately
limited to fresh dispatch attempt 1 and exactly one publication environment
approval. The reviewer must explicitly attest additional-gate review and
supply evidence links; admission alone is not publication authorization.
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

def mode(env):
    value=env.get("BOXWEAVE_RELEASE_APPROVAL_MODE","") or "legacy"
    policy.require(value in ("legacy","native"),"unknown publication approval mode")
    return value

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

def environment(api,*,scope=PRODUCTION_READ):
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

def history(api,run_id,config,*,scope=PRODUCTION_READ):
    require_read_scope(scope,api)
    policy.require(config["name"]==scope.environment,"approval environment scope mismatch")
    rows=api.get("actions/runs/"+str(run_id)+"/approvals")
    policy.require(isinstance(rows,list) and len(rows)<=100,"invalid native approval history")
    matches=[]
    for row in rows:
        envs=row.get("environments")
        policy.require(isinstance(envs,list) and bool(envs),"invalid environment approval record")
        matched=[e for e in envs if e.get("id")==config["id"] or e.get("name")==scope.environment]
        if matched:
            policy.require(len(matched)==1 and matched[0].get("id")==config["id"]
                           and matched[0].get("name")==scope.environment and len(envs)==1,
                           "ambiguous publication environment review")
            matches.append(row)
    return matches

def attestation(review,config,run,*,scope=PRODUCTION_READ):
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
    if row["state"]!="SOURCE_READY":
        approval=publication.validate_capsule(row)["approval"]
        return (approval["acceptance_run_id"],approval["acceptance_attempt"],approval["acceptance_dispatch_source"])
    if not env.get("BW_PUBLICATION_RESUME"):
        run,dispatch=invocation(env)
        return run,1,dispatch
    claim=row["candidate_build"]
    # Do not select a different run/attempt by searching for a convenient PASS.
    # Older candidates whose acceptance occurred in a different invocation
    # still use the exact legacy approval route.
    return claim["run_id"],claim["attempt"],claim["dispatch_source"]

def source_context(root,row,env,reader):
    from release_controller_recovery import delta,head,verify_resume_controller
    controller=head(root)
    if env.get("BW_PUBLICATION_RESUME"):
        verify_resume_controller(root,reader,env)
        changes=delta(root,row["merged_source"],controller)
    else:
        policy.require(controller==row["merged_source"] and reader.protected_head()==controller,
                       "prepared controller source changed")
        changes=[]
    return {"controller":controller,"controller_delta_sha256":policy.fingerprint(changes)}

def make_packet(row,root,env,api,reader):
    policy.require(mode(env)=="native" and env.get("GITHUB_JOB")=="publication-review",
                   "not native read-only review job")
    run=observe_run(api,env)
    config=environment(api)
    policy.require(history(api,run["id"],config)==[],"publication review already exists; use new dispatch")
    bound=identity(row)
    controller=source_context(root,row,env,reader)
    review_kind="publication"
    public=reader.find_release(bound["tag"]) if row["state"]!="SOURCE_READY" else None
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
        report=original_report(api,row["candidate_build"],native_run,native_attempt,native_source)
        publication.checked_report(row,report)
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
    return {"format":1,"scope":"EXACT_NATIVE_PUBLICATION_REVIEW_NOT_AUTHORIZATION",
            "kind":review_kind,"run_id":run["id"],"attempt":1,"dispatch_source":run["head_sha"],
            "repository_id":candidate.REPO_ID,"workflow_id":run["workflow_id"],
            **bound,**controller,**acceptance,"environment":config,"coverage":coverage,
            "review_context":review_context(row),"review_required":SCOPE,"publication_authorized":False}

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
    policy.require(mode(env)=="native" and env.get("GITHUB_JOB")=="publish-prepared",
                   "not native protected publication job")
    packet,original,run=load_packet(api,env)
    config=environment(api)
    policy.require(isinstance(packet,dict) and packet.get("format")==1
                   and packet.get("scope")=="EXACT_NATIVE_PUBLICATION_REVIEW_NOT_AUTHORIZATION"
                   and packet.get("publication_authorized") is False
                   and packet.get("run_id")==run["id"] and packet.get("attempt")==1
                   and packet.get("dispatch_source")==run["head_sha"]
                   and packet.get("repository_id")==candidate.REPO_ID
                   and packet.get("workflow_id")==run["workflow_id"]
                   and packet.get("environment")==config and packet.get("review_required")==SCOPE
                   and packet.get("review_context")==review_context(row)
                   and packet.get("kind") in ("publication","public-reconciliation-only")
                   and all(packet.get(k)==v for k,v in identity(row).items())
                   and all(packet.get(k)==v for k,v in source_context(root,row,env,reader).items()),
                   "native publication review packet changed")
    human=reviewed_attestation(api,run,config)
    proof={"format":1,**identity(row),"acceptance_sha256":packet["acceptance_sha256"],
           "run_id":run["id"],"attempt":1,"dispatch_source":run["head_sha"],
           "controller":packet["controller"],"packet_sha256":policy.fingerprint(packet),
           "artifact_id":original["artifact_id"],"archive_sha256":original["archive_sha256"],
           "environment_id":config["id"],"reviewer_id":human["reviewer_id"],
           "review_sha256":human["review_sha256"],"attestation":human["attestation"]}
    def recheck():
        latest=observe_run(api,env)
        policy.require(environment(api)==config,"publication environment protection changed")
        observed=history(api,run["id"],config)
        policy.require(len(observed)==1 and attestation(observed[0],config,latest)==human,
                       "native publication approval changed")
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
    approval.update(additional_gates_verified=True,approved_by=human["reviewer_login"],
                    evidence=human["evidence"]+["https://github.com/vanishs/boxweave/actions/runs/"+str(run["id"])],
                    native_review=proof)
    # For partial native publication the immutable capsule remains original.
    # A new authorized packet/approval is retained as a separate journal fact.
    if row["state"]=="PUBLISHING":
        stored=publication.validate_capsule(row)["approval"]
        policy.require("native_review" in stored
                       and all(stored.get(k)==approval[k] for k in ("intent_id","plan_sha256","acceptance_sha256",
                               "acceptance_run_id","acceptance_attempt","acceptance_dispatch_source")),
                       "native approval cannot replace original legacy or different capsule")
        return stored,proof,recheck
    return approval,proof,recheck

def validate_proof(proof):
    policy.require(isinstance(proof,dict) and set(proof)=={"format","intent_id","plan_sha256","source","tag",
                   "claim_sha256","candidate_seal_sha256","revision","row_sha256","acceptance_sha256",
                   "run_id","attempt","dispatch_source","controller",
                   "packet_sha256","artifact_id","archive_sha256","environment_id","reviewer_id","review_sha256","attestation"}
                   and type(proof["format"]) is int and proof["format"]==1 and type(proof["attempt"]) is int and proof["attempt"]==1
                   and all(candidate.positive(proof[k]) for k in ("run_id","artifact_id","environment_id","reviewer_id"))
                   and type(proof["revision"]) is int and proof["revision"]>=0
                   and all(isinstance(proof[k],str) and policy.SHA.fullmatch(proof[k]) for k in ("dispatch_source","controller","source"))
                   and all(isinstance(proof[k],str) and policy.DIGEST.fullmatch(proof[k]) for k in ("packet_sha256","archive_sha256","review_sha256","intent_id","plan_sha256",
                             "claim_sha256","candidate_seal_sha256","row_sha256","acceptance_sha256"))
                   and isinstance(proof["attestation"],str) and proof["attestation"].startswith(PREFIX)
                   and len(proof["attestation"])<=4000,"invalid native approval receipt")
    policy.parse_tag(proof["tag"])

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

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args();env=os.environ
    policy.require(not env.get("GH_TOKEN"),"review packet must not receive App write credential")
    token=env["ACTIONS_READ_TOKEN"]
    row=RemoteStore(Transport(token)).get(key_for(env))
    policy.require(row is not None,"original publication intent not found")
    from release_publication_http import HTTP,Publisher
    reader=Publisher(HTTP(token),None,None)
    result=make_packet(row,Path.cwd(),env,fetch.Actions(token),reader)
    with args.output.open("xb") as out:out.write(policy.json_bytes(result))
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
            out.write("Review the immutable artifact, original native results and each applicable additional gate/limitation. If satisfied, use Review deployments and enter the following attestation prefix followed by the actual reviewed evidence URLs (space-separated):\n\n")
            out.write(PREFIX+"\n\n")
            out.write("Reject if evidence is missing. No hashes or JSON to copy. Approval is only for this run, attempt and packet.\n")
    print("PUBLICATION_REVIEW_PACKET_READY",result["tag"],policy.fingerprint(result))

if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
        from release_status import emit_failure
        raise SystemExit("PUBLICATION_REVIEW_BLOCKED: "+emit_failure(exc,"publication-review")) from None
