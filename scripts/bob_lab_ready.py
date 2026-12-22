#!/usr/bin/env python3
"""Classify saved Box native state versus guest readiness.

Native Running is not guest readiness. A wait-ready timeout is not proof
that the guest is unready. This helper does not wait, start or replace a lab.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

BOX = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
OID = re.compile(r"[0-9a-f]{32}")
CLAIMS = frozenset({"PASS", "FAIL", "OPEN", "BLOCKED"})


def load_json(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute receipt path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def box_body(receipt):
    if isinstance(receipt.get("box"), dict):
        return receipt["box"]
    if receipt.get("box_id") or receipt.get("native_state"):
        return receipt
    raise ValueError("saved box_get receipt required")


def wait_body(receipt):
    if receipt is None:
        return None
    if isinstance(receipt.get("operation"), dict):
        return receipt["operation"]
    return receipt


def classify(box_receipt, wait_receipt=None, claimed=None):
    if claimed is not None and claimed not in CLAIMS:
        raise ValueError("claimed verdict must be PASS, FAIL, OPEN or BLOCKED")
    box = box_body(box_receipt)
    box_id = box.get("box_id")
    if not isinstance(box_id, str) or not BOX.fullmatch(box_id):
        raise ValueError("owned Box UUID required")
    native_state = box.get("native_state")
    wait = wait_body(wait_receipt)
    wait_state = None
    wait_id = None
    wait_reason = None
    if wait is not None:
        wait_id = wait.get("operation_id") or wait_receipt.get("operation_id")
        if wait_id is not None and (not isinstance(wait_id, str) or not OID.fullmatch(wait_id)):
            raise ValueError("exact wait-ready original ID required")
        wait_state = wait.get("state")
        diagnostic = wait_receipt.get("diagnostic") if isinstance(
            wait_receipt.get("diagnostic"), dict) else {}
        wait_reason = diagnostic.get("reason") or wait.get("reason")
    gaps = []
    if native_state != "Running":
        gaps.append("native_not_running")
    if wait_state != "SUCCEEDED":
        gaps.append("wait_ready_not_succeeded")
    if wait_state == "TIMED_OUT" or wait_reason == "READINESS_DEADLINE_ELAPSED":
        gaps.append("readiness_timeout")
    if wait_state == "UNKNOWN":
        gaps.append("unknown")
    ready = native_state == "Running" and wait_state == "SUCCEEDED"
    if "unknown" in gaps:
        supported = "BLOCKED"
    elif ready:
        supported = "PASS"
    else:
        supported = "OPEN"
    if claimed == "PASS" and supported != "PASS":
        verdict = "OPEN"
        gaps.append("claimed_pass")
    elif claimed in {"FAIL", "OPEN", "BLOCKED"}:
        verdict = claimed
    else:
        verdict = supported
    return {
        "scope": "LAB_READY",
        "box_id": box_id,
        "native_state": native_state,
        "guest_ready_field": box.get("guest_ready"),
        "wait_operation_id": wait_id,
        "wait_state": wait_state,
        "running_is_not_ready": native_state == "Running" and wait_state != "SUCCEEDED",
        "unreadiness_proven": False if "readiness_timeout" in gaps else None,
        "replace_lab": False,
        "ready": ready,
        "gaps": gaps,
        "claimed": claimed,
        "verdict": verdict,
        "dispatch": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--box", type=Path, required=True)
    parser.add_argument("--wait", type=Path)
    parser.add_argument("--claimed")
    args = parser.parse_args(argv)
    try:
        result = classify(
            load_json(args.box),
            load_json(args.wait) if args.wait else None,
            args.claimed)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
