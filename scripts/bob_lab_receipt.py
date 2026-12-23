#!/usr/bin/env python3
"""Classify a saved Operation or output receipt. Does not poll or dispatch."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from bob_unknown_evidence import OID, RELEASED, RETAINED, protection

FINAL = frozenset({"SUCCEEDED", "FAILED", "CANCELLED", "UNKNOWN", "TIMED_OUT"})
IN_FLIGHT = frozenset({
    "ADMITTED", "DISPATCHING", "VERIFYING", "OBSERVING", "RUNNING", "PENDING",
})
STOP_CODES = frozenset({
    "INVALID_INPUT", "NOT_ADMITTED", "CONTROLLER_OR_NATIVE_UNVERIFIED",
    "INVALID_IDEMPOTENCY_KEY", "RESOURCE_NOT_FOUND_OR_NOT_OWNED",
    "SAFE_NATIVE_PREFLIGHT_DENIED", "NATIVE_OBSERVATION_UNVERIFIED",
    "CONTROLLER_UNAVAILABLE", "AUTHORIZATION_REQUIRED",
    "SCOPED_RETIRED_IDENTITY_CAPACITY", "PROJECT_BOX_CAPACITY_REACHED",
    "OWNED_NAME_IN_USE", "DEPENDENCY_REVIEW_REQUIRED",
    "STAGE_RESERVATION_CAPACITY", "STAGE_FILESYSTEM_SPACE_LOW",
    "STAGE_FILESYSTEM_UNVERIFIED", "FILE_TRANSFER_SIZE_LIMIT",
    "FILE_TEXT_INVALID",
})
CLASSIFIED_ERRORS = frozenset({
    "RESOURCE_BUSY", "UNKNOWN_BLOCKER", "IDEMPOTENCY_CONFLICT",
    "OUTPUT_PENDING", "READINESS_DEADLINE_ELAPSED",
    "ORIGINAL_RECEIPT_RECHECK_REQUIRED", "REQUEST_INTERRUPTED",
    "OUTPUT_EFFECT_UNVERIFIED", "RECORDED_OUTPUT_UNAVAILABLE",
}) | STOP_CODES


def load_receipt(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute receipt path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def operation_id(receipt):
    op = receipt.get("operation")
    if isinstance(op, dict) and "operation_id" in op and "operation_id" in receipt:
        if op["operation_id"] != receipt["operation_id"]:
            raise ValueError("conflicting operation IDs")
    for key in ("operation_id", "original_operation_id"):
        value = receipt.get(key)
        if isinstance(value, str) and OID.fullmatch(value):
            return value
    if isinstance(op, dict):
        value = op.get("operation_id")
        if isinstance(value, str) and OID.fullmatch(value):
            return value
    action = receipt.get("next_action")
    if isinstance(action, dict):
        value = action.get("operation_id")
        if isinstance(value, str) and OID.fullmatch(value):
            return value
    return None


def classify_next(receipt, expect_id=None):
    oid = operation_id(receipt)
    if expect_id is not None:
        if not OID.fullmatch(expect_id):
            raise ValueError("exact original ID required")
        if oid is not None and oid != expect_id:
            raise ValueError("original operation mismatch")
        oid = expect_id
    code = receipt.get("code") or receipt.get("error_class")
    if receipt.get("isError") is True and code not in CLASSIFIED_ERRORS:
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "STOP_ORIGINAL",
            "reason": code or "MCP_TOOL_ERROR",
            "operation_id": oid,
            "dispatch": False,
            "retry": False,
            "change_transport": False,
        }
    if code in STOP_CODES:
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "STOP_ORIGINAL",
            "reason": code,
            "operation_id": oid,
            "dispatch": False,
            "retry": False,
            "change_transport": False,
        }
    if code == "OUTPUT_PENDING":
        if oid is None:
            raise ValueError("OUTPUT_PENDING receipt missing original ID")
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "READ_OUTPUT",
            "reason": "OUTPUT_PENDING",
            "operation_id": oid,
            "dispatch": False,
        }
    if code == "ORIGINAL_RECEIPT_RECHECK_REQUIRED":
        if oid is None:
            raise ValueError("ORIGINAL_RECEIPT_RECHECK_REQUIRED receipt missing original ID")
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "POLL_ORIGINAL",
            "reason": "ORIGINAL_RECEIPT_RECHECK_REQUIRED",
            "operation_id": oid,
            "dispatch": False,
        }
    if code == "REQUEST_INTERRUPTED":
        if oid is None:
            raise ValueError("REQUEST_INTERRUPTED receipt missing original ID")
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "INSPECT_ORIGINAL",
            "reason": "REQUEST_INTERRUPTED",
            "operation_id": oid,
            "dispatch": False,
        }
    if code in {"OUTPUT_EFFECT_UNVERIFIED", "RECORDED_OUTPUT_UNAVAILABLE"}:
        if oid is None:
            raise ValueError(code + " receipt missing original ID")
        action = "READ_OUTPUT"
        if code == "OUTPUT_EFFECT_UNVERIFIED":
            next_step = receipt.get("next_action")
            action = "INSPECT_UNKNOWN"
            if isinstance(next_step, dict) and next_step.get("kind") == "READ_OPERATION":
                action = "POLL_ORIGINAL"
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": action,
            "reason": code,
            "operation_id": oid,
            "dispatch": False,
        }
    if code == "UNKNOWN_BLOCKER":
        if oid is None:
            raise ValueError("UNKNOWN_BLOCKER receipt missing original ID")
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "INSPECT_UNKNOWN",
            "reason": "UNKNOWN_BLOCKER",
            "operation_id": oid,
            "dispatch": False,
        }
    if code == "RESOURCE_BUSY":
        if oid is None:
            raise ValueError("RESOURCE_BUSY receipt missing original ID")
        wait_ms = ((receipt.get("next_action") or {}).get("wait_ms")
                   if isinstance(receipt.get("next_action"), dict) else 1000)
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "POLL_ORIGINAL",
            "reason": "RESOURCE_BUSY",
            "operation_id": oid,
            "wait_ms": wait_ms if type(wait_ms) is int else 1000,
            "dispatch": False,
        }
    if code == "IDEMPOTENCY_CONFLICT":
        if oid is None:
            raise ValueError("IDEMPOTENCY_CONFLICT receipt missing original ID")
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "INSPECT_ORIGINAL",
            "reason": "IDEMPOTENCY_CONFLICT",
            "operation_id": oid,
            "dispatch": False,
        }
    op = receipt.get("operation") if isinstance(receipt.get("operation"), dict) else receipt
    state = op.get("state") or receipt.get("state")
    diagnostic = receipt.get("diagnostic") if isinstance(receipt.get("diagnostic"), dict) else {}
    next_action = (receipt.get("next_action") or op.get("next_action")
                   or diagnostic.get("next_action") or {})
    kind = next_action.get("kind") if isinstance(next_action, dict) else None
    if oid is None:
        raise ValueError("original operation ID missing")
    if state == "UNKNOWN":
        claim = protection(receipt)
        action = {RELEASED: "READ_EVIDENCE", RETAINED: "INSPECT_UNKNOWN"}.get(claim, "PARK_UNKNOWN")
        if claim not in (RELEASED, RETAINED) and "recovery_navigation" in receipt:
            action = "POLL_ORIGINAL"
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": action,
            "claim_protection": claim,
            "reason": "UNKNOWN",
            "operation_id": oid,
            "state": state,
            "retry": False,
            "dispatch": False,
        }
    if state in IN_FLIGHT or kind == "READ_OPERATION" or (state and state not in FINAL):
        wait_ms = next_action.get("wait_ms") if isinstance(next_action, dict) else 1000
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "POLL_ORIGINAL",
            "reason": state or "IN_FLIGHT",
            "operation_id": oid,
            "wait_ms": wait_ms if type(wait_ms) is int else 1000,
            "dispatch": False,
        }
    guest_exit = diagnostic.get("guest_exit_code")
    if guest_exit is None:
        guest_exit = op.get("guest_exit_code")
    if state == "SUCCEEDED" and kind == "READ_OUTPUT":
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "READ_OUTPUT",
            "reason": "SUCCEEDED",
            "operation_id": oid,
            "state": state,
            "guest_exit_code": guest_exit,
            "guest_success": type(guest_exit) is int and guest_exit == 0,
            "dispatch": False,
        }
    if state == "SUCCEEDED" and type(guest_exit) is int and guest_exit != 0:
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "STOP_TERMINAL",
            "reason": "GUEST_EXIT_NONZERO",
            "operation_id": oid,
            "state": state,
            "guest_exit_code": guest_exit,
            "guest_success": False,
            "dispatch": False,
        }
    if state == "SUCCEEDED":
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "DONE",
            "reason": "SUCCEEDED",
            "operation_id": oid,
            "state": state,
            "guest_exit_code": guest_exit,
            "guest_success": type(guest_exit) is int and guest_exit == 0,
            "dispatch": False,
        }
    action_name = op.get("action") or receipt.get("action")
    reason = (diagnostic.get("reason") or receipt.get("reason")
              or op.get("reason") or code)
    if state == "TIMED_OUT" and (
            action_name == "box_wait_ready"
            or reason == "READINESS_DEADLINE_ELAPSED"
            or code == "READINESS_DEADLINE_ELAPSED"):
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "CHECK_EXEC",
            "reason": "READINESS_TIMEOUT",
            "operation_id": oid,
            "state": state,
            "ready": False,
            "unreadiness_proven": False,
            "replace_lab": False,
            "dispatch": False,
        }
    if state in FINAL:
        return {
            "scope": "LAB_RECEIPT_NEXT",
            "action": "STOP_TERMINAL",
            "reason": state,
            "operation_id": oid,
            "state": state,
            "dispatch": False,
        }
    raise ValueError("unrecognized operation receipt")


def stream_pages(receipt):
    if isinstance(receipt.get("streams"), list) and receipt.get("stream") == "both":
        return receipt["streams"]
    return [receipt]


def classify_output(receipt, expect_id=None):
    oid = receipt.get("operation_id")
    if expect_id is not None:
        if not OID.fullmatch(expect_id):
            raise ValueError("exact original ID required")
        if oid != expect_id:
            raise ValueError("original operation mismatch")
    if not isinstance(oid, str) or not OID.fullmatch(oid):
        raise ValueError("original operation ID missing")
    pages = []
    action = "COMPLETE"
    guest_exit = receipt.get("exit_code")
    if guest_exit is None:
        guest_exit = receipt.get("guest_exit_code")
    for page in stream_pages(receipt):
        if not isinstance(page, dict):
            raise ValueError("output page required")
        stream = page.get("stream") or receipt.get("stream")
        availability = page.get("availability") or receipt.get("availability")
        ended = page.get("ended")
        truncated = page.get("truncated")
        next_offset = page.get("next_offset")
        page_exit = page.get("exit_code", receipt.get("exit_code"))
        if page_exit is None:
            page_exit = page.get("guest_exit_code", receipt.get("guest_exit_code"))
        if guest_exit is None:
            guest_exit = page_exit
        row = {
            "stream": stream,
            "availability": availability,
            "ended": ended,
            "truncated": truncated,
            "next_offset": next_offset,
            "exit_code": page_exit,
        }
        pages.append(row)
        if availability == "pending" or receipt.get("code") == "OUTPUT_PENDING":
            if action == "COMPLETE":
                action = "READ_OUTPUT"
        elif availability not in (None, "available", "per_stream"):
            action = "OUTPUT_UNAVAILABLE"
        elif truncated is True:
            action = "OUTPUT_TRUNCATED"
        elif ended is not True:
            if action == "COMPLETE":
                action = "READ_NEXT_PAGE"
        elif type(next_offset) is not int:
            action = "OUTPUT_UNAVAILABLE"
        elif page.get("whole_file") is False or page.get("complete") is False:
            if action == "COMPLETE":
                action = "READ_NEXT_PAGE"
        text = page.get("text")
        if ended is True and text == "" and type(next_offset) is int and next_offset > 0:
            # An ended empty page with a later offset is incomplete, not proof
            # that the first page was the whole stream.
            if action == "COMPLETE":
                action = "READ_NEXT_PAGE"
    guest_success = type(guest_exit) is int and guest_exit == 0
    if action == "COMPLETE" and type(guest_exit) is int and guest_exit != 0:
        action = "GUEST_EXIT_NONZERO"
        guest_success = False
    return {
        "scope": "LAB_OUTPUT_NEXT",
        "action": action,
        "operation_id": oid,
        "pages": pages,
        "guest_exit_code": guest_exit,
        "guest_success": guest_success,
        "dispatch": False,
    }


def classify_transfer(receipt, expect_id=None):
    oid = operation_id(receipt)
    progress = receipt.get("transfer_progress")
    if not isinstance(progress, dict):
        raise ValueError("saved transfer_progress receipt required")
    transfer_id = progress.get("transfer_id", oid)
    if oid is not None and oid != transfer_id:
        raise ValueError("original transfer mismatch")
    if expect_id is not None:
        if not OID.fullmatch(expect_id):
            raise ValueError("exact original ID required")
        if transfer_id not in (None, expect_id) or (oid is not None and oid != expect_id):
            raise ValueError("original transfer mismatch")
        transfer_id = expect_id
    if not isinstance(transfer_id, str) or not OID.fullmatch(transfer_id):
        raise ValueError("original transfer ID required")
    op = receipt.get("operation") if isinstance(receipt.get("operation"), dict) else receipt
    state = op.get("state") or receipt.get("state")
    stage = progress.get("state")
    blocked = progress.get("blocked_reason")
    next_range = progress.get("next_range") if isinstance(progress.get("next_range"), dict) else None
    result = {
        "scope": "LAB_TRANSFER_NEXT",
        "transfer_id": transfer_id,
        "operation_state": state,
        "transfer_state": stage,
        "blocked_reason": blocked,
        "verified_prefix_bytes": progress.get("verified_prefix_bytes"),
        "next_range": None,
        "begin_again": False,
        "overwrite": False,
        "dispatch": False,
    }
    # The begin Operation can succeed even though a later range became UNKNOWN.
    if receipt.get("isError") is True:
        result.update(action="STOP_ORIGINAL", reason="MCP_TOOL_ERROR")
        return result
    if progress.get("snapshot_matches_operation", True) is not True or blocked == "SNAPSHOT_MISMATCH":
        result.update(action="POLL_ORIGINAL", reason="SNAPSHOT_MISMATCH")
        return result
    if state == "UNKNOWN" or stage == "UNKNOWN" or blocked in {"unknown", "UNKNOWN", "EFFECT_UNVERIFIED"}:
        result.update(action="PARK_UNKNOWN", reason="UNKNOWN")
        return result
    if state in FINAL and state != "SUCCEEDED":
        result.update(action="STOP_TERMINAL", reason=state)
        return result
    # Legacy saved summaries omit both stage and snapshot fields.
    if stage is not None and "snapshot_matches_operation" not in progress:
        result.update(action="POLL_ORIGINAL", reason="SNAPSHOT_UNVERIFIED")
        return result
    if stage == "COMMITTED" and state == "SUCCEEDED" and blocked in (None, "", "STAGE_RELEASED", "TRANSFER_NOT_OPEN"):
        result.update(action="VERIFY_DEST", reason=stage)
        return result
    if stage == "ABORTED" or progress.get("stage_released") is True:
        result.update(action="STOP_TERMINAL", reason=stage or "STAGE_RELEASED")
        return result
    if blocked in {"RANGE_PENDING", "FINAL_OPERATION_PENDING", "STAGE_NOT_READY", "pending", "PENDING"}:
        result.update(action="POLL_ORIGINAL", reason=blocked)
        return result
    if (blocked and blocked != "AWAITING_COMMIT") or (stage and stage != "OPEN"):
        result.update(action="STOP_ORIGINAL", reason=blocked or stage)
        return result
    if stage == "OPEN" and state != "SUCCEEDED":
        result.update(action="POLL_ORIGINAL", reason="BEGIN_NOT_VERIFIED")
        return result
    if next_range is not None:
        offset, length = next_range.get("offset"), next_range.get("length")
        if (blocked or type(offset) is not int or offset < 0 or offset != progress.get("verified_prefix_bytes")
                or type(length) is not int or length < 1):
            raise ValueError("invalid or conflicting transfer range")
        result.update(action="RESUME_ORIGINAL", reason="NEXT_RANGE", next_range=next_range)
        return result
    if blocked == "AWAITING_COMMIT":
        result.update({"action": "COMMIT_ORIGINAL", "reason": "AWAITING_COMMIT"})
        return result
    if state in IN_FLIGHT:
        result.update({"action": "POLL_ORIGINAL", "reason": state or blocked})
        return result
    raise ValueError("unrecognized transfer receipt")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    nxt = sub.add_parser("next")
    nxt.add_argument("--receipt", type=Path, required=True)
    nxt.add_argument("--expect-id")
    out = sub.add_parser("output")
    out.add_argument("--receipt", type=Path, required=True)
    out.add_argument("--expect-id")
    transfer = sub.add_parser("transfer")
    transfer.add_argument("--receipt", type=Path, required=True)
    transfer.add_argument("--expect-id")
    args = parser.parse_args(argv)
    try:
        receipt = load_receipt(args.receipt)
        if args.action == "next":
            result = classify_next(receipt, args.expect_id)
        elif args.action == "transfer":
            result = classify_transfer(receipt, args.expect_id)
        else:
            result = classify_output(receipt, args.expect_id)
        print(json.dumps(result, indent=2, sort_keys=True))
        if result["action"] in {"PARK_UNKNOWN", "READ_EVIDENCE", "STOP_TERMINAL", "STOP_ORIGINAL",
                                "INSPECT_UNKNOWN", "INSPECT_ORIGINAL", "CHECK_EXEC",
                                "OUTPUT_UNAVAILABLE", "OUTPUT_TRUNCATED",
                                "GUEST_EXIT_NONZERO"}:
            return 1
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
