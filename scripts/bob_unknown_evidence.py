"""Shared UNKNOWN receipt interpretation and read-only installed lab assertions.

A list row is only a navigation hint. An unlock witness additionally needs
consistent original, evidence and separate recovery receipt reads.
"""
import re
import time

OID = re.compile(r"[0-9a-f]{32}")
RELEASED = "REVIEWED_RELEASED"
RETAINED = "RETAINED"
UNVERIFIED = "UNVERIFIED"
RELEASE_LIMIT = "CLAIM_RELEASED_OUTCOME_UNKNOWN"
RETAIN_LIMIT = "PROTECTION_RETAINED_NO_REPLAY"


def _object(value):
    return value if isinstance(value, dict) else {}


def wait_operation(client, operation_id, seconds=120):
    """Require the exact terminal receipt, not the last in-flight observation."""
    if not isinstance(operation_id, str) or not OID.fullmatch(operation_id):
        raise ValueError("exact operation ID required")
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        view = client.call("operation_get", {"operation_id": operation_id, "wait_ms": 2000}).structured
        op = _object(view.get("operation"))
        if view.get("operation_id") != operation_id or op.get("operation_id") != operation_id:
            raise ValueError("operation_get returned a different original")
        if op.get("state") in ("SUCCEEDED", "FAILED", "CANCELLED", "UNKNOWN", "TIMED_OUT"):
            return view
    raise ValueError("terminal receipt not observed: " + operation_id)


def require_succeeded(receipt, label):
    op = (receipt or {}).get("operation") or receipt or {}
    if op.get("state") != "SUCCEEDED":
        raise ValueError("%s ended as %s/%s" % (label, op.get("state"), op.get("error_class") or ""))
    if op.get("action") == "box_exec":
        exit_code = _object(receipt.get("diagnostic")).get("guest_exit_code")
        if type(exit_code) is not int or exit_code != 0:
            raise ValueError(label + ": guest exit 0 not verified")
    return op


def unknown_route(row):
    """Only interpret next_action on an original receipt, never on inspect."""
    oid = row.get("operation_id")
    if row.get("state") != "UNKNOWN" or not isinstance(oid, str) or not OID.fullmatch(oid):
        raise ValueError("exact UNKNOWN original required")
    action = _object(row.get("next_action"))
    if action.get("operation_id") == oid:
        if (action.get("kind") == "READ_EVIDENCE" and action.get("tool") == "box_activity_get"
                and action.get("view") == "evidence"):
            return "READ_EVIDENCE"
        if (action.get("kind") == "INSPECT_RECOVERY" and action.get("tool") == "operation_recover"
                and action.get("mode") == "inspect"):
            return "INSPECT_RECOVERY"
    return "RECHECK_ORIGINAL"


def protection(view, *, evidence=False):
    """Read a full operation_get view or an activity.evidence snapshot."""
    row = _object(view.get("original" if evidence else "operation"))
    nav = _object(view.get("recovery_navigation"))
    if (view.get("isError") is True or row.get("state") != "UNKNOWN" or nav.get("operation_state") != "UNKNOWN"
            or nav.get("source") != "SQLITE_SNAPSHOT"
            or nav.get("next_action") != row.get("next_action")):
        return UNVERIFIED
    diagnostic = _object(view.get("diagnostic"))
    if not evidence and (view.get("operation_id") != row.get("operation_id")
                         or view.get("recovery_snapshot_matches_operation") is not True
                         or diagnostic.get("next_action", row.get("next_action")) != row.get("next_action")):
        return UNVERIFIED
    route = unknown_route(row)
    claim = nav.get("claim_protection")
    if route == "READ_EVIDENCE" and claim == RELEASED and nav.get("disposition") == RELEASE_LIMIT:
        expected, opposite = RELEASE_LIMIT, RETAIN_LIMIT
    elif (route == "INSPECT_RECOVERY" and claim == RETAINED and nav.get("disposition") in
          ("INSPECT_REQUIRED", "NETWORK_LEGACY_RELEASE_REVIEW_REQUIRED", "CLOSURE_EVIDENCE_UNVERIFIED")):
        expected, opposite = RETAIN_LIMIT, RELEASE_LIMIT
    else:
        return UNVERIFIED
    if evidence:
        limits = view.get("limitations")
        if (not isinstance(limits, list) or expected not in limits or opposite in limits
                or "HOST_LOCAL_REVIEW_NO_REPLAY" in limits):
            return UNVERIFIED
    return claim


def require_interrupted(view, operation_id, box_id):
    """Never substitute another UNKNOWN on this Box for the interrupted Exec."""
    op = _object(view.get("operation"))
    if (view.get("operation_id") != operation_id or op.get("action") != "box_exec"
            or (op.get("box_uuid") or op.get("box_id")) != box_id
            or protection(view) != RETAINED):
        raise ValueError("interrupted Exec was not the exact retained UNKNOWN")
    return op


def require_released_history(client, operation_id, label, *, unlock_id, box_id=None, replay=None):
    """Verify current-candidate readers. Only call read tools, even for replay."""
    if (not isinstance(unlock_id, str) or not OID.fullmatch(unlock_id)
            or unlock_id == operation_id):
        raise ValueError(label + ": distinct unlock Operation required")
    got = client.call("operation_get", {"operation_id": operation_id}).structured
    if (got.get("operation_id") != operation_id or protection(got) != RELEASED
            or _object(got.get("diagnostic")).get("next_action") != got["operation"]["next_action"]):
        raise ValueError(label + ": unverified released original")
    original = got["operation"]
    if box_id is not None and (original.get("box_uuid") or original.get("box_id")) != box_id:
        raise ValueError(label + ": original Box mismatch")

    def check_row(row, reader):
        if (row.get("operation_id") != operation_id or row.get("state") != "UNKNOWN"
                or unknown_route(row) != "READ_EVIDENCE"):
            raise ValueError(f"{label}: {reader} missing exact UNKNOWN history")

    for reader, rows in (("operation_list", client.walk_operations(state="UNKNOWN")),
                         ("overview", client.walk_activity("overview"))):
        check_row(next((r for r in rows if r.get("operation_id") == operation_id), {}), reader)
    if replay is not None:
        check_row(replay.get("operation", replay), "same-key replay")

    ev = _object(client.activity("evidence", operation_id=operation_id).get("evidence"))
    if (protection(ev, evidence=True) != RELEASED
            or ev["original"]["operation_id"] != operation_id):
        raise ValueError(label + ": inconsistent activity evidence")

    attempt = client.call("operation_get", {"operation_id": unlock_id}).structured
    op = _object(attempt.get("operation"))
    nav = _object(attempt.get("recovery_navigation"))
    link = _object(nav.get("original_link"))
    if (attempt.get("recovery_snapshot_matches_operation") is not True
            or attempt.get("operation_id") != unlock_id or op.get("operation_id") != unlock_id
            or op.get("action") != "operation_recover" or op.get("state") != "SUCCEEDED"
            or nav.get("source") != "SQLITE_SNAPSHOT" or nav.get("operation_state") != "SUCCEEDED"
            or nav.get("disposition") != "UNKNOWN_UNLOCKED"
            or link.get("original_operation_id") != operation_id or link.get("operation_id") != unlock_id
            or link.get("disposition") != "UNKNOWN_UNLOCKED" or link.get("state") != "SUCCEEDED"):
        raise ValueError(label + ": unlock receipt does not link to original")
