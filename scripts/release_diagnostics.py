"""Read-only, redacted journal status and recommended next action.

A recorded result is not a fresh remote verification. This command never
advances an intent or supplies an approval decision.
"""
import argparse
import json
import os
from pathlib import Path

import release_intent as intent
import release_version_plan as policy
from release_intent_http import Transport
from release_intent_remote_store import RemoteStore

ACTIONS={
    "PLANNED":"Resume the original preparation.",
    "BRANCH_PENDING":"Reconcile original version branch; do not create another.",
    "BRANCH_READY":"Resume original version PR preparation.",
    "PR_PENDING":"Reconcile original version PR; inspect its actual state.",
    "PR_READY":"Inspect original required quality-gate and normal PR merge.",
    "MERGE_PENDING":"Read back original merge; do not replay an uncertain effect.",
    "SOURCE_READY":"Recover original candidate and acceptance; if unavailable, review pre-publication retirement.",
    "NO_RELEASE":"No release was planned; stop.",
    "BLOCKED":"Inspect original effects and required check. Resume or review retirement, not a competing intent.",
    "PUBLISHING":"Reconcile original publication tag/draft/assets/visibility; never retire.",
    "PUBLISHED":"Resume original metadata-only closeout if incomplete; use the recorded public receipt and current authenticated identity.",
    "RETIRED":"Terminal retired intent; a fresh plan may use the released reservation if still unoccupied.",
}


def describe(row):
    intent.validate_intent(row)
    state=row["state"]
    claim=row.get("candidate_build",{})
    close=row.get("closeout",{})
    receipt=row.get("publication_receipt",{})
    pub=row.get("publication",{})
    from release_acceptance_reference import current_reference
    ref=current_reference(row) or {}
    next_action=ACTIONS[state]
    lightweight=row["plan"].get("version_mode")=="rc-tag-only-v1"
    if state=="SOURCE_READY" and row.get("candidate_seal_sha256"):
        next_action=("Use resume_publication with the original RC intent; verify its distribution seal and current authorization; do not rebuild."
                     if lightweight else "Recover exact original acceptance and reviewed approval; do not rebuild.")
    if ref and state=="SOURCE_READY":
        next_action="Use resume_publication with this intent and bound acceptance. If evidence is invalid, resume with its exact supersede_acceptance digest for full native replay."
    if lightweight and state=="SOURCE_READY" and not row.get("candidate_seal_sha256"):
        next_action="Use resume with the original RC intent to recover its reserved build/package, not a new source selection."
    if state=="PUBLISHED" and close.get("stage")=="COMPLETE":
        next_action="Recorded delivery complete; independently read public result when required."
    status={"PUBLISHING":"PUBLICATION_RECONCILIATION_REQUIRED","PUBLISHED":"PUBLISHED_METADATA_PENDING",
            "SOURCE_READY":"ORIGINAL_CANDIDATE_RESERVED" if claim else "SOURCE_PREPARED",
            "BLOCKED":"VALIDATION_FAILED","NO_RELEASE":"NO_RELEASE","RETIRED":"RETIRED"}.get(state,"PREPARATION_PENDING")
    if state=="PUBLISHED" and close.get("stage")=="COMPLETE":
        status="PUBLISHED_METADATA_COMPLETE"
    return {"status":status,"scope":"JOURNAL_RECORDED_STATE_ONLY","intent_id":row["intent_id"],
            "revision":row["revision"],"state":state,"tag":row["plan"].get("tag"),
            "plan_sha256":row["plan_sha256"],"original_source":row["source"],
            "prepared_source":row.get("merged_source"),"original_run_id":row["run_id"],
            "version_pr":row.get("pr_number"),"build_run_id":claim.get("run_id"),
            **({"distribution_scope":"RC_ONLY_NATIVE_NOT_RUN","rc_origin":row["plan"]["rc_origin"]} if lightweight else {}),
            "build_attempt":claim.get("attempt"),"candidate_seal_sha256":row.get("candidate_seal_sha256"),
            "publication_stage":row.get("publication_stage"),"release_id":row.get("release_id"),
            "acceptance_sha256":pub.get("acceptance_sha256",ref.get("report_sha256")),
            "acceptance_run_id":pub.get("approval",{}).get("acceptance_run_id",ref.get("producer",{}).get("run_id")),
            "acceptance_attempt":pub.get("approval",{}).get("acceptance_attempt",ref.get("producer",{}).get("attempt")),
            "acceptance_artifact_id":ref.get("original",{}).get("artifact_id"),
            "acceptance_reference_count":len(row.get("acceptance_refs",[])),
            "native_reauthorization_count":len(row.get("native_reauthorizations",[])),
            "controller_migration_count":len(row.get("controller_migrations",[])),"original_candidate_artifact_id":pub.get("original_artifact_id"),
            "publication_receipt_recorded":bool(receipt),"closeout_stage":close.get("stage"),
            "metadata_pr":close.get("pr_number"),
            "retired_predecessors":row["plan"].get("retired_predecessors",[]),
            "retirement_review_sha256":row.get("retirement",{}).get("review_sha256"),
            "blocked_from":row.get("blocked_from") if state=="BLOCKED" else None,
            "blocked_category":("QUALITY_GATE" if row.get("reason")=="Required quality-gate failed" else "REVIEW_ORIGINAL_EFFECTS") if state=="BLOCKED" else None,
            "next_action":next_action,"fresh_remote_verification":False,"host_deployment":"NOT_PERFORMED"}



def observe_controls(row,api):
    """Read-only hosted control observation, not a new release authorization.

    The original approval is replayed only as data through the new button
    validator. It does not approve this invocation, and a prior nonempty
    comment does not establish an actual empty-comment hosted delivery.
    """
    from release_native_approval import environment, automatic_environment, history, button_approval
    result={"scope":"CONTROL_POLICY_OBSERVATION_ONLY","publication_authorized":False,
            "new_publication":"NOT_RUN","empty_comment_hosted_delivery":"NOT_RUN",
            "automatic_rc_hosted_delivery":"NOT_RUN"}
    manual=None
    for key,read in (("manual_environment",environment),("automatic_rc_environment",automatic_environment)):
        try:
            config=read(api)
            result[key]={"status":"POLICY_OBSERVED","id":config["id"],
                         "name":config["name"],"protection_sha256":config["protection_sha256"],
                         "branch_policy_sha256":config["branch_policy_sha256"]}
            if key=="manual_environment":
                manual=config
        except (ValueError,KeyError,TypeError,OSError,RuntimeError):
            result[key]={"status":"POLICY_UNESTABLISHED"}
    result["historical_button_readback"]={"status":"NOT_ESTABLISHED"}
    proof=row.get("publication",{}).get("approval",{}).get("native_review",{})
    if manual and proof.get("format") in (1,2):
        try:
            run_id=proof["run_id"]
            run=api.get("actions/runs/"+str(run_id))
            from release_repository import PRODUCTION
            from release_native_approval import WORKFLOW
            policy.require(run.get("id")==run_id and run.get("run_attempt")==proof["attempt"]
                           and run.get("head_sha")==proof["dispatch_source"]
                           and run.get("head_branch")=="v1" and run.get("event")=="workflow_dispatch"
                           and run.get("path","").split("@",1)[0]==WORKFLOW
                           and run.get("repository",{}).get("id")==PRODUCTION.id
                           and run.get("head_repository",{}).get("id")==PRODUCTION.id
                           and run.get("status")=="completed" and run.get("conclusion")=="success"
                           and proof["environment_id"]==manual["id"],
                           "historical approval invocation not established")
            observed=history(api,run_id,manual)
            policy.require(len(observed)==1,"historical approval ambiguous")
            button=button_approval(observed[0],manual,run)
            policy.require(button["reviewer_id"]==proof["reviewer_id"]
                           and button["review_sha256"]==proof["review_sha256"],
                           "historical approval readback changed")
            result["historical_button_readback"]={"status":"ORIGINAL_REVIEW_MATCHED",
                  "run_id":run_id,"review_sha256":button["review_sha256"]}
        except (ValueError,KeyError,TypeError,OSError,RuntimeError):
            pass
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--intent",required=True)
    p.add_argument("--output",type=Path)
    p.add_argument("--observe",action="store_true",help="One-shot original run/artifact and public release metadata only")
    p.add_argument("--observe-controls",action="store_true",help="Observe live Environment policies and historical approval; no new authorization")
    args=p.parse_args()
    policy.require(not args.observe_controls or args.observe,"control observation requires read-only remote observation")
    policy.require(policy.DIGEST.fullmatch(args.intent),"invalid intent identity")
    row=RemoteStore(Transport(os.environ["GH_TOKEN"])).get(args.intent)
    policy.require(row is not None,"original intent not found")
    result=describe(row)
    if args.observe:
        from release_artifact_fetch import Actions
        from release_publication_http import HTTP,Publisher
        from release_diagnostic_observations import observe,guidance
        api=Actions(os.environ["GH_TOKEN"])
        observation=observe(row,api,Publisher(HTTP(),None,None))
        result["observations"]=observation
        result["status"],result["next_action"]=guidance(row,result,observation)
        if args.observe_controls:
            result["release_controls"]=observe_controls(row,api)
    from release_status import write_summary
    write_summary(result)
    raw=json.dumps(result,sort_keys=True,indent=2)
    if args.output:
        with args.output.open("x",encoding="utf-8") as out:
            out.write(raw+"\n")
    print(raw)


if __name__=="__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as exc:
        from release_status import emit_failure
        raise SystemExit("DIAGNOSTIC_UNAVAILABLE: "+emit_failure(exc,"diagnostics")) from None
