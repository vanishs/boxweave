"""Bounded continuation review of exact originals, without replay or recovery effects."""
from __future__ import annotations

import re

from mcp_suite_batch import inspect_journal
from mcp_testkit import FINAL_STATES
from mcp_operation import OID

SHA = re.compile(r"[0-9a-f]{40}")
PROJECT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")
STATE = re.compile(r"[A-Z_]{1,64}")


def controller_identity(client, project, commit):
    if not isinstance(project,str) or not PROJECT.fullmatch(project) or not isinstance(commit,str) or not SHA.fullmatch(commit):
        raise ValueError("expected live controller Project and commit required")
    if getattr(client,"allow_mutations",False):
        raise ValueError("continuation observer requires read-only client")
    host=client.host_status()
    if host.get("native",{}).get("project")!=project or host.get("commit")!=commit:
        raise ValueError("controller identity mismatch")
    return {"project":project,"commit":commit}


def recovery_review(client, original, *, project, commit):
    """Read the maintained recovery diagnosis, not a new recovery effect."""
    if not isinstance(original,str) or not OID.fullmatch(original):
        raise ValueError("exact original ID required")
    identity=controller_identity(client,project,commit)
    before=client.operation_get(original)
    if before.get("operation_id")!=original:
        raise ValueError("original identity mismatch")
    reply=client.call("operation_recover",{"mode":"inspect","operation_id":original}).structured
    diagnosis=reply.get("diagnosis")
    if (not isinstance(diagnosis,dict) or diagnosis.get("original_operation_id")!=original
            or reply.get("native_retried") is not False or reply.get("recovery") is not None):
        raise ValueError("invalid read-only recovery diagnosis")
    if diagnosis.get("original_state")!=before.get("state"):
        raise ValueError("original state changed during observation")
    fields={}
    for field in ("original_action","original_state","claim_protection","disposition",
                  "reason","proposed_action","native_observation","evidence_source"):
        value=diagnosis.get(field)
        if isinstance(value,str) and re.fullmatch(r"[a-zA-Z0-9_]{1,128}",value):
            fields[field]=value
    if "disposition" not in fields or "original_state" not in fields:
        raise ValueError("incomplete diagnosis")
    next_action=reply.get("next_action")
    kind=next_action.get("kind") if isinstance(next_action,dict) else None
    if not isinstance(kind,str) or not STATE.fullmatch(kind):
        kind="REVIEW_REQUIRED"
    return {"scope":"NATIVE_RECOVERY_INSPECTION_ONLY","controller":identity,
            "operation_id":original,"diagnosis":fields,"native_next_action":kind,
            "verdict":"NOT_REQUIRED" if fields["disposition"]=="NOT_REQUIRED" else "REVIEW_REQUIRED",
            "native_retried":False,"safe_to_retry_unknown":False}


def review(path, *, expected_run, client=None, project=None, commit=None):
    recorded = inspect_journal(path)
    if recorded["run_id"] != expected_run:
        raise ValueError("journal run identity mismatch")
    originals = recorded["known_originals"]
    if len(originals)>128:
        raise ValueError("original review budget exceeded")
    pending = []
    for row in recorded["steps"]:
        intent = row.get("intent",{})
        if not intent:
            continue
        if type(intent.get("mutation")) is not bool:
            raise ValueError("unclassified journal intent")
        if not intent["mutation"]:
            continue
        receipt = row.get("receipt",{})
        if row.get("verdict") != "PASS" or not receipt.get("operation_id"):
            pending.append({"step":row["step"],"original":receipt.get("operation_id"),
                            "recorded_verdict":row.get("verdict","UNFINISHED")})
    if len(pending)>128:
        raise ValueError("pending review budget exceeded")
    result={"scope":"RECORDED_CONTINUATION_REVIEW","run_id":expected_run,
            "recorded_verdict":recorded["recorded_verdict"],
            "journal_complete":recorded["journal_complete"],"pending":pending,
            "original_count":len(originals),"observations":[],
            "safe_to_retry_unknown":False}
    if client is None:
        result["verdict"]=("REVIEW_REQUIRED" if pending or not recorded["journal_complete"]
                           or recorded["recorded_verdict"]!="PASS" else "RECORDED_COMPLETE")
        return result
    result["controller"]=controller_identity(client,project,commit)
    result["scope"]="LIVE_ORIGINAL_OBSERVATION_NOT_POSTCONDITION"
    for oid in originals:
        op=client.operation_get(oid)
        if op.get("operation_id")!=oid or op.get("work_ref")!=expected_run:
            raise ValueError("original or work identity mismatch")
        state=op.get("state")
        if not isinstance(state,str) or not STATE.fullmatch(state):
            raise ValueError("unrecognized original state")
        next_check=("INSPECT_ORIGINAL_RECOVERY" if state=="UNKNOWN" else
                    "OBSERVE_ORIGINAL" if state not in FINAL_STATES else
                    "VERIFY_POSTCONDITION")
        result["observations"].append({"operation_id":oid,"state":state,"next_check":next_check})
    missing=any(row["original"] is None for row in pending)
    result["next_check"]=("REVIEW_WORK_HISTORY_NO_RECEIPT" if missing else
                          "REVIEW_ORIGINALS_AND_POSTCONDITIONS")
    result["verdict"]="REVIEW_REQUIRED"
    if (recorded["journal_complete"] and recorded["recorded_verdict"]=="PASS"
            and not pending and all(r["state"]=="SUCCEEDED" for r in result["observations"])):
        result["verdict"]="RECORDED_COMPLETE_ORIGINALS_OBSERVED"
    return result
