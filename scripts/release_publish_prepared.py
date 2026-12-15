"""Controlled publication of a verified prepared candidate; disabled by default.

Only the protected publication job may invoke this entry point. The dedicated
environment must supply reviewed approval for the exact acceptance digest.
No production enablement is performed by this code.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

import release_artifact_fetch as fetch
import release_candidate as candidate
import release_intent as intents
import release_publication as publication
import release_publication_http as http
import release_version_plan as policy
from release_intent_http import Transport
from release_intent_remote_store import RemoteStore
from release_plan import load_json

WORKFLOW="vanishs/boxweave/.github/workflows/v1-release-orchestration.yml@refs/heads/v1"


def context(env):
    policy.require(env.get("GITHUB_ACTIONS")=="true"
                   and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
                   and env.get("GITHUB_REPOSITORY")=="vanishs/boxweave"
                   and env.get("GITHUB_REF")=="refs/heads/v1"
                   and env.get("GITHUB_REF_PROTECTED")=="true"
                   and env.get("GITHUB_WORKFLOW_REF")==WORKFLOW
                   and env.get("GITHUB_JOB")=="publish-prepared"
                   and env.get("BOXWEAVE_RELEASE_ROUTE")=="unified"
                   and env.get("BOXWEAVE_RELEASE_PUBLICATION_ENABLED")=="true",
                   "protected publication environment not enabled")


def bind_approval(approval,row,*,seal_sha256,acceptance_sha256):
    """Normalize a reviewed exact candidate preapproval to the original report.

    The caller has independently verified the complete current core report,
    or is reconciling an already bound publication capsule. Never creates a
    PASS for an additional gate, and never changes the original authorization.
    """
    policy.require(approval and approval["intent_id"]==row["intent_id"]
                   and approval["plan_sha256"]==row["plan_sha256"],"approval does not bind original intent")
    if approval.get("format")=="PREAPPROVED_EXACT_CANDIDATE_V1":
        policy.require(approval["source"]==row["merged_source"]
                       and approval["candidate_seal_sha256"]==seal_sha256
                       and row.get("candidate_seal_sha256")==seal_sha256,
                       "preapproval candidate identity changed")
        result={k:v for k,v in approval.items() if k not in ("format","source","candidate_seal_sha256")}
        result["acceptance_sha256"]=acceptance_sha256
        return result
    policy.require(approval.get("acceptance_sha256")==acceptance_sha256,
                   "approval acceptance identity changed")
    return approval


def exact_report(api,claim,root,directory,run_id,attempt,dispatch_source,*,bound_digest=None,reference=None):
    from release_evidence_reuse import exact_report as recover
    options={"reference":reference} if reference is not None else {}
    return recover(api,claim,root,directory,run_id,attempt,dispatch_source,
                   allow_reconstruction=True,bound_digest=bound_digest,**options)


def run(store,publisher,actions,row,root,env,approval,*,native_proof=None):
    intents.validate_intent(row)
    if env.get("BW_PUBLICATION_RESUME"):
        from release_controller_recovery import verify_resume_controller
        policy.require(env["BW_PUBLICATION_RESUME"]==row["intent_id"],"wrong original resume intent")
        verify_resume_controller(root,publisher,env)
    policy.require(row["state"] in ("SOURCE_READY","PUBLISHING","PUBLISHED"),"intent not prepared for publication")
    if row["state"]!="SOURCE_READY":
        value=publication.validate_capsule(row)
        release=publication.original_release(publisher,row,value)
        if release is not None and release.get("draft") is False:
            return publication.reconcile(store,publisher,row)
        policy.require(row["state"]=="PUBLISHING","published release missing")
        # Missing/expired candidate can never cause a rebuild. Current source
        # must still match for any further mutation.
        publisher.require_authorized(approval)
        approval=bind_approval(approval,row,seal_sha256=value["seal_sha256"],
                               acceptance_sha256=value["acceptance_sha256"])
        policy.require(approval==value["approval"],"original approval changed")
        publisher.approval=approval
    from release_rc_distribution import enabled,candidate_data as rc_data
    if enabled(row):
        with rc_data(root,row,publisher,env) as data:
            publisher.rc_context=(root,row,env)
            publisher.candidate_root=data
            return run_candidate(store,publisher,actions,row,data,env,approval,None,native_proof=native_proof)
    from release_controller_recovery import ordinary_recovery
    if env.get("BW_PUBLICATION_RESUME") or ordinary_recovery(env):
        from release_controller_recovery import candidate_data
        with candidate_data(root,row,publisher,actions,env) as (data,guard):
            publisher.controller_guard=guard
            publisher.candidate_root=data
            return run_candidate(store,publisher,actions,row,data,env,approval,guard,native_proof=native_proof)
    publisher.candidate_root=root
    return run_candidate(store,publisher,actions,row,root,env,approval,None,native_proof=native_proof)


def run_candidate(store,publisher,actions,row,root,env,approval,guard,*,native_proof=None):
    claim=row["candidate_build"]
    from release_rc_distribution import enabled,exact_report as rc_report
    lightweight=enabled(row)
    from release_acceptance_reference import current_reference,require_approval
    reference=current_reference(row)
    options={"reference":reference} if reference is not None else {}
    if reference is not None and approval is not None:
        require_approval(row,approval)
    policy.require(policy.git(root,"rev-parse","HEAD").decode().strip()==claim["source"],"prepared source changed")
    if guard is None:
        publisher.require_candidate_source(claim["source"])
    with tempfile.TemporaryDirectory(prefix="boxweave-publish-") as tmp:
        directory=Path(tmp)/"assets"
        if row["state"]=="SOURCE_READY":
            publisher.require_authorized(approval)
            policy.require(approval and approval["intent_id"]==row["intent_id"]
                           and approval["plan_sha256"]==row["plan_sha256"],"approval does not bind original intent")
            run_id,attempt,dispatch=(approval["acceptance_run_id"],approval["acceptance_attempt"],
                                     approval["acceptance_dispatch_source"])
            if lightweight:
                policy.require((run_id,attempt,dispatch)==(claim["run_id"],claim["attempt"],claim["dispatch_source"]),
                               "approval must refer to original RC distribution")
            elif not env.get("BW_PUBLICATION_RESUME"):
                policy.require((run_id,attempt,dispatch)==(int(env["GITHUB_RUN_ID"]),int(env["GITHUB_RUN_ATTEMPT"]),env["GITHUB_SHA"]),
                               "approval must refer to this original acceptance")
            report=rc_report(actions,row,root,directory) if lightweight else exact_report(
                actions,claim,root,directory,run_id,attempt,dispatch,
                bound_digest=row.get("candidate_seal_sha256"),**options)
            from release_seal_journal import verify
            verify(report["candidate"],row.get("candidate_seal_sha256"))
            approval=bind_approval(approval,row,seal_sha256=policy.fingerprint(report["candidate"]),
                                   acceptance_sha256=policy.fingerprint(report))
            publisher.approval=approval
            if native_proof is not None:
                from release_native_approval import validate_bound_proof
                validate_bound_proof(row,native_proof,{"acceptance_sha256":policy.fingerprint(report),
                                                      "seal_sha256":policy.fingerprint(report["candidate"])})
                publisher.native_authorization()
            # Callback is limited to the report just re-evaluated above in this
            # invocation; no caller-supplied external PASS record.
            def verify(r,d,p):
                policy.require(r==report and d==directory and p==root,
                               "publication report was not independently verified")
            publisher.verify_candidate=verify
            prs=[] if lightweight else http.verified_pr_delta(publisher.http,root,row["plan"]["stable_baseline"]["source"],claim["source"])
            row=publication.begin(store,publisher,row,report,prs,approval,directory,root,guard=guard)
        else:
            if native_proof is not None:
                # A fresh approval of a partial publication must recheck the
                # original core evidence after admission, not just asset bytes.
                report=rc_report(actions,row,root,directory) if lightweight else exact_report(
                    actions,claim,root,directory,approval["acceptance_run_id"],
                    approval["acceptance_attempt"],approval["acceptance_dispatch_source"],
                    bound_digest=row["publication"]["seal_sha256"],**options)
                policy.require(policy.fingerprint(report)==row["publication"]["acceptance_sha256"],
                               "original accepted report changed after review")
                seal=report["candidate"]
            else:
                seal=fetch.acquire_prepared(actions,claim,root,directory,
                                            bound_digest=row["publication"]["seal_sha256"])
            policy.require(policy.fingerprint(seal)==row["publication"]["seal_sha256"],
                           "original accepted candidate differs")
            if native_proof is not None:
                from release_native_approval import validate_bound_proof
                validate_bound_proof(row,native_proof,row["publication"])
                publisher.native_authorization()
                policy.require(store.get(row["intent_id"])==row,"stale native reauthorization record")
                row=intents.transition(store,row,"PUBLISHING",
                                       native_reauthorizations=[*row.get("native_reauthorizations",[]),native_proof])
            if guard is not None:
                facts=guard.facts(row,approval)
                if facts:
                    policy.require(store.get(row["intent_id"])==row,"stale migration record")
                    row=intents.transition(store,row,"PUBLISHING",**facts)
        # At most one observed effect per advance, bounded; no internal retries.
        # A lost reply exits and leaves durable original intent for next dispatch.
        for _ in range(20):
            if row["state"]=="PUBLISHED":
                return row
            publisher.bind(row["publication"],row.get("release_id"))
            row=publication.advance(store,publisher,row,directory,root,approval,guard=guard)
        raise ValueError("publication observation budget exhausted; reconcile original")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output",type=Path)
    mode.add_argument("--public-quota-preflight",action="store_true")
    a=p.parse_args()
    env=os.environ
    context(env)
    if a.public_quota_preflight:
        policy.require(not env.get("GH_TOKEN") and not env.get("GITHUB_TOKEN"),
                       "quota preflight must run before publication credential mint")
        try:
            http.wait_for_public_quota(http.HTTP())
        except (ValueError,OSError,RuntimeError,TypeError,KeyError,AttributeError) as exc:
            from release_status import emit_failure
            emit_failure(exc,"public-quota-preflight")
            return 1
        return 0
    resume=env.get("BW_PUBLICATION_RESUME","")
    claim_raw=env.get("BW_BUILD_CLAIM","")
    if resume:
        policy.require(policy.DIGEST.fullmatch(resume),"invalid original publication identity")
        key=resume
    else:
        from release_build_claim import validate
        key=validate(load_json(claim_raw))["intent_id"]
    from release_native_approval import verify_packet
    approval=None
    token=env.get("GH_TOKEN")
    transport=Transport(token,installation=True)
    publisher=http.Publisher(http.HTTP(token,publication_readback=True),approval,None,installation_proof=transport)
    if resume:
        from release_controller_recovery import verify_resume_controller
        verify_resume_controller(Path.cwd(),publisher,env)
    store=RemoteStore(transport)
    row=store.get(key)
    policy.require(row is not None,"original intent not found")
    policy.require(env.get("BW_CHANNEL",row["plan"]["channel"])==row["plan"]["channel"],
                   "publication channel differs from original intent")
    if resume:
        policy.require(row["state"] in ("SOURCE_READY","PUBLISHING","PUBLISHED"),"original intent is not source-ready")
    actions=fetch.Actions(env.get("ACTIONS_READ_TOKEN"))
    approval,proof,recheck=verify_packet(actions,row,Path.cwd(),env,publisher)
    publisher.approval=approval
    publisher.native_authorization=recheck
    recheck()
    transport.require_write_access()
    result=run(store,publisher,actions,row,Path.cwd(),env,approval,native_proof=proof)
    with a.output.open("x",encoding="utf-8") as out:
        json.dump(result["publication_receipt"],out,sort_keys=True)
    from release_status import write_summary
    receipt=result["publication_receipt"]
    write_summary({"status":"PUBLISHED_EXACT_READBACK","reason":"Exact public asset bytes, tag and release identity were independently verified.",
                   "intent_id":result["intent_id"],"tag":receipt["tag"],"source":receipt["source"],
                   "release_id":receipt["release_id"],
                   "next_action":("RC delivery recorded; Stable selector unchanged." if result["plan"].get("version_mode")=="rc-tag-only-v1"
                                  else "Follow the metadata-only closeout; public visibility is not metadata COMPLETE.")})
    print("PUBLISHED_EXACT_READBACK",receipt["tag"],receipt["release_id"])


if __name__=="__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    try:
        raise SystemExit(main())
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
        from release_status import emit_failure
        raise SystemExit("PUBLICATION_BLOCKED: "+emit_failure(exc,"publication")) from None
