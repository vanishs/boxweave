"""Read-only BOB continuation from an explicitly reviewed recovery receipt.

No new approval, credential issuance, native dispatch or replay. Independently
read the original and its separate recovery through existing authorized MCP.
A durable ledger observation is not proof of native poststate or operability.
"""
from pathlib import Path
import json

from bob_lifecycle import (MAX_PLAN, ORIGINAL, RECOVERY_OUTCOMES, binding,
                           exact_text, issue_review, verify)
from bob_workspace import absolute, file_record, new_directory, read_reviewed_object, write_json


LOCAL_REASONS = {
    "UPDATE_CLAIM_RELEASED": "EXPIRED_CONTAINED_UPDATE_CLAIM_RELEASE_NO_OUTCOME",
    "LOCAL_CLAIM_CLOSED": "CONTAINED_LOCAL_CLAIM_CLOSED_OUTCOME_UNKNOWN",
}


def matching_link(link, original, recovery, disposition, review):
    if not isinstance(link, dict):
        return False
    return (link.get("original_operation_id") == original
            and link.get("operation_id") == recovery
            and link.get("state") == "SUCCEEDED"
            and link.get("disposition") == disposition
            and type(link.get("at_ns")) is int and link["at_ns"] > 0
            and isinstance(link.get("reason"), str) and bool(link["reason"])
            and (disposition not in LOCAL_REASONS or link["reason"] == LOCAL_REASONS[disposition])
            and (link.get("review_sha256") == review if disposition != "SETTLED"
                 else link.get("review_sha256", review) == review))


def receipt_identity(operation):
    if not isinstance(operation, dict):
        return None
    if not all(isinstance(operation.get(k), str) and ORIGINAL.fullmatch(operation[k])
               for k in ("operation_id", "tracking_id")):
        return None
    return tuple(operation.get(k, "") for k in (
        "operation_id", "tracking_id", "action", "state", "native_operation_id",
        "box_uuid", "incarnation"))


def inspect_views(project, original, recovery, native, original_view, recovery_view, activity):
    """Independently cross-check exact IDs and typed disposition, not labels."""
    disposition, state, protection = RECOVERY_OUTCOMES[native["leaf"]]
    def mapping(value):
        if not isinstance(value, dict):
            raise ValueError("malformed MCP observation")
        return value
    original_view, recovery_view, activity = map(mapping, (original_view, recovery_view, activity))
    op = mapping(original_view.get("operation", {}))
    rec = mapping(recovery_view.get("operation", {}))
    nav = mapping(original_view.get("recovery_navigation", {}))
    recnav = mapping(recovery_view.get("recovery_navigation", {}))
    evidence = mapping(activity.get("evidence", {}))
    evnav = mapping(evidence.get("recovery_navigation", {}))
    coverage = mapping(activity.get("coverage_details", {}))
    def exact_link(n):
        links = n.get("recent_recoveries", [])
        if not isinstance(links, list):
            return None
        exact = [link for link in links if isinstance(link, dict)
                 and link.get("operation_id") == recovery]
        if len(exact) == 1 and matching_link(exact[0], original, recovery, disposition, native["review"]):
            return exact[0]
        return None
    def state_matches(n):
        return (n.get("source") == "SQLITE_SNAPSHOT"
                and n.get("operation_state") == state
                and n.get("claim_protection") == protection
                and n.get("disposition") == ("RECOVERY_SETTLED" if disposition == "SETTLED"
                                             else "CLAIM_RELEASED_OUTCOME_UNKNOWN")
                and exact_link(n) is not None)
    reviews = evidence.get("reviews", [])
    if not isinstance(reviews, list):
        raise ValueError("malformed activity reviews")
    link = exact_link(nav)
    other_link = exact_link(evnav)
    recovery_link = recnav.get("original_link")
    expected_audits = (["RECOVERY_SETTLED"] if disposition == "SETTLED"
                       else ["RECOVERY_"+disposition, "RELEASED"])
    matching_audits = [row.get("decision") for row in reviews
                       if isinstance(row, dict) and link is not None
                       and row.get("at_ns") == link["at_ns"]]
    checks = {
        "scope": (activity.get("source") == "SQLITE_SNAPSHOT"
                  and activity.get("scope") == project
                  and coverage.get("authorized_project_only") is True
                  and coverage.get("sqlite_snapshot_only") is True
                  and activity.get("truncated") is False),
        "original": (original != recovery and op.get("operation_id") == original
                     and op.get("state") == state and receipt_identity(op) is not None),
        "recovery": (rec.get("operation_id") == recovery and rec.get("action") == "operation_recover"
                     and rec.get("state") == "SUCCEEDED" and receipt_identity(rec) is not None
                     and not rec.get("native_operation_id")
                     and (disposition not in LOCAL_REASONS
                          or (bool(op.get("box_uuid")) and rec.get("box_uuid") == op.get("box_uuid")))
                     and recnav.get("source") == "SQLITE_SNAPSHOT"
                     and recnav.get("operation_state") == "SUCCEEDED"
                     and matching_link(recnav.get("original_link"), original, recovery,
                                       disposition, native["review"])),
        "original_navigation": state_matches(nav),
        "activity_original": (receipt_identity(op) is not None
                              and receipt_identity(op) == receipt_identity(evidence.get("original"))
                              and state_matches(evnav)),
        "exact_recovery_link": link is not None and link == other_link == recovery_link,
        "activity_provenance": (nav.get("unknown_incident") == evnav.get("unknown_incident")
                                and (state != "UNKNOWN" or isinstance(nav.get("unknown_incident"), dict))),
        "activity_audit": (all(isinstance(d, str) for d in matching_audits)
                           and sorted(matching_audits) == sorted(expected_audits)),
    }
    return {"checks": checks,
            "verdict": "INDEPENDENT_DURABLE_RECOVERY_VERIFIED" if all(checks.values()) else "REVIEW_REQUIRED",
            "original": original, "recovery_operation": recovery,
            "expected_original_state": state, "expected_claim_protection": protection,
            "native_live_verified": False, "operability_verified": False,
            "next_check": "INDEPENDENT_NATIVE_OR_NEW_WORK_POSTCONDITION"}


def observe_recovery(review_dir, receipt_sha, output_dir, *, client):
    review_dir = absolute(review_dir)
    receipt = read_reviewed_object(review_dir / "review.json", receipt_sha)
    if (receipt.get("scope") != "LOCAL_LIFECYCLE_REVIEW"
            or receipt.get("verdict") != "PLAN_READY_FOR_EXPLICIT_REVIEW"
            or receipt.get("approval_granted") is not False):
        raise ValueError("exact original reviewed plan required")
    bound = receipt["binding"]
    if bound.get("action") != "recover-issue":
        raise ValueError("recovery review required")
    root, commit, project = (Path(bound["source"]["root"]), bound["source"]["commit"], bound["project"])
    original = bound["original"]
    if binding(root, commit, "recover-issue", project,
               issue=bound["issue"], original=original) != bound:
        raise ValueError("original source or installed identity changed")
    plan_record = receipt["native_plan"]
    if plan_record["path"] != str(review_dir / "native/plan.stdout.json"):
        raise ValueError("original plan path differs")
    plan_text = exact_text(plan_record)
    # Historical plan verification only. Never treat an expired review as
    # current approval or invoke lifecycle apply from this read-only route.
    native = issue_review(plan_text, bound, now_ns=json.loads(plan_text)["issued_ns"])
    applied = review_dir / "apply"
    intent = read_reviewed_object(applied/"intent.json", file_record(applied/"intent.json")["sha256"])
    if any(intent.get(k) != v for k, v in {
            "receipt_sha256": receipt_sha, "source_commit": commit,
            "action": "recover-issue", "project": project, "issue": bound["issue"],
            "original": original}.items()):
        raise ValueError("original dispatch intent differs")
    index = read_reviewed_object(applied/"index.json", file_record(applied/"index.json")["sha256"])
    local = verify(root, bound, native, applied)
    if (index.get("scope") != "LOCAL_LIFECYCLE_EXECUTION" or index.get("action") != "recover-issue"
            or index.get("project") != project or index.get("verdict") != "DURABLE_REVIEW_VERIFIED"
            or index.get("apply", {}).get("exit_code") != 0
            or local.get("verdict") != "DURABLE_REVIEW_VERIFIED" or index.get("verify") != local):
        raise ValueError("original recovery outcome requires local inspection")
    recovery = local["recovery_operation"]
    if absolute(output_dir).is_relative_to(review_dir):
        raise ValueError("observation must be separate from original receipt")
    directory = new_directory(output_dir, outside=root)
    write_json(directory/"intent.json", {"scope": "READ_ONLY_RECOVERY_OBSERVATION",
                "project": project, "original": original, "recovery_operation": recovery,
                "review_sha256": native["review"], "receipt_sha256": receipt_sha,
                "local_apply": file_record(applied/"apply.log", MAX_PLAN)})
    original_view = client.call("operation_get", {"operation_id": original}).structured
    write_json(directory/"original.json", original_view)
    recovery_view = client.call("operation_get", {"operation_id": recovery}).structured
    write_json(directory/"recovery.json", recovery_view)
    activity = client.activity("evidence", operation_id=original)
    write_json(directory/"activity.json", activity)
    result = inspect_views(project, original, recovery, native, original_view, recovery_view, activity)
    write_json(directory/"index.json", result)
    return result
