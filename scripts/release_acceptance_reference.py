"""Durable references to independently verified native acceptance reports.

The reference is append-only before publication; publication freezes the
selected report and its exact producer. Never search for a convenient PASS.
"""
from contextlib import nullcontext
from pathlib import Path
import os
import tempfile
import zipfile

import release_version_plan as policy
import release_candidate as candidate


def current_reference(row):
    refs=row.get("acceptance_refs",[])
    return refs[-1] if refs else None


def validate_reference(row,ref):
    from release_native_recovery import invocation,invocation_tuple
    policy.require(isinstance(ref,dict) and set(ref)=={
        "format","claim_sha256","seal_sha256","report_sha256","producer","original","supersedes"}
        and type(ref["format"]) is int and ref["format"]==1
        and row["candidate_build"]["format"]==1
        and ref["claim_sha256"]==policy.fingerprint(row["candidate_build"])
        and ref["seal_sha256"]==row["candidate_seal_sha256"]
        and policy.DIGEST.fullmatch(ref["report_sha256"])
        and (ref["supersedes"] is None or policy.DIGEST.fullmatch(ref["supersedes"])),
        "invalid durable native acceptance reference")
    producer=ref["producer"]
    policy.require(invocation(*invocation_tuple(producer))==producer,"invalid acceptance producer")
    original=ref["original"]
    policy.require(set(original)=={"workflow_id","run_id","attempt","job_id","artifact_id","name","source",
                                    "archive_sha256","archive_size","created_at","expires_at"}
                   and original["source"]==row["merged_source"]
                   and (original["run_id"],original["attempt"])==invocation_tuple(producer)[:2]
                   and original["name"]==f"prepared-native-crosswalk-{producer['run_id']}-{producer['attempt']}"
                   and all(candidate.positive(original[k]) for k in ("workflow_id","job_id","artifact_id","archive_size"))
                   and policy.DIGEST.fullmatch(original["archive_sha256"])
                   and candidate.timestamp(original["created_at"])<candidate.timestamp(original["expires_at"]),
                   "invalid durable acceptance artifact identity")
    return ref


def require_report(row,report):
    ref=current_reference(row)
    if ref is not None:
        from release_native_recovery import report_invocation
        validate_reference(row,ref)
        policy.require(ref["report_sha256"]==policy.fingerprint(report)
                       and ref["producer"]==report_invocation(report),
                       "report differs from bound acceptance")
    return ref


def require_approval(row,approval):
    ref=current_reference(row)
    if ref is not None:
        p=ref["producer"]
        policy.require(approval.get("acceptance_sha256")==ref["report_sha256"]
                       and approval.get("acceptance_run_id")==p["run_id"]
                       and approval.get("acceptance_attempt")==p["attempt"]
                       and approval.get("acceptance_dispatch_source")==p["dispatch_source"],
                       "approval differs from bound acceptance")


def read_reference(api,row,ref):
    from release_evidence_reuse import original_report
    from release_native_recovery import invocation_tuple
    validate_reference(row,ref)
    report,original=original_report(api,row["candidate_build"],*invocation_tuple(ref["producer"]),with_origin=True)
    policy.require(original==ref["original"] and policy.fingerprint(report)==ref["report_sha256"]
                   and policy.fingerprint(report["candidate"])==ref["seal_sha256"],
                   "bound acceptance artifact changed")
    return report


def require_supersession(api,row,requested,resume):
    prior=current_reference(row)
    if prior is None:
        policy.require(not requested,"no prior acceptance to supersede")
        return
    policy.require(requested==prior["report_sha256"] and resume==row["intent_id"],
                   "acceptance already bound; use resume_publication or explicitly supersede its digest")
    # A fresh dispatch of the exact intent and exact previous digest is the
    # explicit request; normal protected publication review remains mandatory.
    # Complete authenticated inventory/validation failure is not a PASS.
    # HTTP/transport failures propagate, not permission to supersede.
    try:
        report=read_reference(api,row,prior)
        from release_evidence_reuse import revalidate_native
        revalidate_native(api,row["candidate_build"],report["candidate"],report)
        from release_artifact_fetch import quality_checks
        from release_acceptance import quality_check
        policy.require(quality_check(quality_checks(api,row["merged_source"]),row["merged_source"])==report["quality"],
                       "prior acceptance quality evidence changed")
    except (ValueError,KeyError,TypeError,zipfile.BadZipFile):
        print("PRIOR_ACCEPTANCE_INVALID: explicit digest-pinned full replay",flush=True)
        return
    raise ValueError("prior acceptance is still valid; use resume_publication")


def bind(store,row,ref):
    import release_intent as intents
    intents.validate_intent(row)
    policy.require(row["state"]=="SOURCE_READY" and store.get(row["intent_id"])==row,
                   "stale acceptance reference journal")
    validate_reference(row,ref)
    prior=current_reference(row)
    if prior==ref:
        return row
    policy.require(ref["supersedes"]==(prior["report_sha256"] if prior else None),
                   "acceptance supersession identity mismatch")
    result=intents.transition(store,row,"SOURCE_READY",acceptance_refs=[*row.get("acceptance_refs",[]),ref])
    policy.require(store.get(row["intent_id"])==result,"acceptance reference readback mismatch")
    return result


def main():
    import release_artifact_fetch as fetch
    from release_intent_http import Transport
    from release_intent_remote_store import RemoteStore
    from release_intent_github import GithubIntentAPI
    from release_build_claim import validate
    from release_plan import load_json
    from release_controller_recovery import ordinary_recovery,candidate_data,head,independent_advance
    from release_evidence_reuse import original_report,exact_report
    from release_native_recovery import current_invocation,invocation_tuple
    env=os.environ
    policy.require(env.get("GITHUB_JOB")=="acceptance-bind"
                   and env.get("BOXWEAVE_RELEASE_ROUTE")=="unified"
                   and env.get("BOXWEAVE_RELEASE_PREPARATION_ENABLED")=="true",
                   "protected acceptance binding not enabled")
    producer=current_invocation(env)
    claim=validate(load_json(env["BW_BUILD_CLAIM"]))
    policy.require(claim["format"]==1,"lightweight RC cannot bind native acceptance")
    transport=Transport(env["GH_TOKEN"],installation=True)
    transport.require_write_access()
    store=RemoteStore(transport)
    row=store.get(claim["intent_id"])
    policy.require(row is not None and row["state"]=="SOURCE_READY" and row["candidate_build"]==claim,
                   "acceptance binding claim changed")
    api=fetch.Actions(env["ACTIONS_READ_TOKEN"])
    reader=GithubIntentAPI(transport)
    root=Path.cwd()
    retained,original=original_report(api,claim,*invocation_tuple(producer),with_origin=True)
    ref={"format":1,"claim_sha256":policy.fingerprint(claim),"seal_sha256":row["candidate_seal_sha256"],
         "report_sha256":policy.fingerprint(retained),"producer":producer,"original":original,
         "supersedes":env.get("BW_SUPERSEDE_ACCEPTANCE") or None}
    validate_reference(row,ref)
    # Idempotent after a lost response; still reverify exact report and bytes.
    if current_reference(row)!=ref:
        require_supersession(api,row,env.get("BW_SUPERSEDE_ACCEPTANCE",""),env.get("BW_RESUME_INTENT",""))
    if ordinary_recovery(env):
        data_context=candidate_data(root,row,reader,api,env)
    else:
        policy.require(head(root)==claim["source"],"acceptance binding source changed")
        independent_advance(root,claim["source"],reader.protected_head())
        data_context=nullcontext((root,None))
    with data_context as (data,guard),tempfile.TemporaryDirectory(prefix="boxweave-bind-acceptance-") as tmp:
        report=exact_report(api,claim,data,Path(tmp)/"assets",*invocation_tuple(producer),
                            bound_digest=row["candidate_seal_sha256"],reference=ref)
        policy.require(report==retained,"acceptance report changed during binding")
        if guard is not None:
            guard.check(claim["source"])
            guard.before_visibility()
        else:
            independent_advance(root,claim["source"],reader.protected_head())
        result=bind(store,row,ref)
    if env.get("GITHUB_OUTPUT"):
        with Path(env["GITHUB_OUTPUT"]).open("a",encoding="utf-8") as out:
            out.write("report_sha256="+ref["report_sha256"]+"\n")
    print("NATIVE_ACCEPTANCE_BOUND",ref["report_sha256"],"revision",result["revision"],flush=True)


if __name__=="__main__":
    from ci_read_metrics import GLOBAL
    try:
        main()
    finally:
        GLOBAL.emit()
