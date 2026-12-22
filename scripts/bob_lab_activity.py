#!/usr/bin/env python3
"""Classify a saved box_activity_get receipt. Does not recover UNKNOWN.

An empty page, a remaining cursor, truncated coverage or
attention_complete=false cannot certify that no unseen work remains.
native_network comparison is observation, not recovery authority.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

OID = re.compile(r"[0-9a-f]{32}")
BOX = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def load_json(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute receipt path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def activity_body(receipt):
    if isinstance(receipt.get("activity"), dict):
        return receipt["activity"]
    if receipt.get("source") or receipt.get("coverage") or "operations" in receipt:
        return receipt
    raise ValueError("saved box_activity_get receipt required")


def classify(receipt):
    body = activity_body(receipt)
    cursor = body.get("next_cursor") or receipt.get("next_cursor")
    truncated = body.get("truncated") is True
    attention = body.get("attention_complete")
    operations = body.get("operations") if isinstance(body.get("operations"), list) else []
    issues = body.get("issues") if isinstance(body.get("issues"), list) else []
    native = body.get("native_network") if isinstance(body.get("native_network"), dict) else None
    unknown = []
    for row in operations:
        if not isinstance(row, dict):
            raise ValueError("activity operation record required")
        oid = row.get("operation_id")
        if oid is not None and (not isinstance(oid, str) or not OID.fullmatch(oid)):
            raise ValueError("original operation ID required")
        if row.get("state") == "UNKNOWN" and oid:
            unknown.append({
                "operation_id": oid,
                "action": row.get("action"),
                "box_id": row.get("box_id") or row.get("box_uuid"),
            })
    recorded_issues = []
    for row in issues:
        if not isinstance(row, dict):
            raise ValueError("activity issue record required")
        box_id = row.get("box_id")
        if box_id is not None and (not isinstance(box_id, str) or not BOX.fullmatch(box_id)):
            raise ValueError("owned Box UUID required")
        recorded_issues.append({
            "reason": row.get("reason"),
            "box_id": box_id,
            "operation_id": row.get("operation_id"),
        })
    gaps = []
    if cursor:
        gaps.append("next_cursor")
    if truncated:
        gaps.append("truncated")
    if attention is not True:
        gaps.append("attention_incomplete")
    if unknown:
        gaps.append("unknown")
    if recorded_issues:
        gaps.append("issues")
    if native is not None:
        if native.get("cross_source_atomic") is True:
            raise ValueError("native_network comparison is not atomic proof")
        if native.get("entire_project_inventory_scanned") is not True:
            gaps.append("native_inventory_unscanned")
    incomplete = bool(cursor or truncated or attention is not True)
    if unknown:
        verdict = "BLOCKED"
    elif incomplete or recorded_issues:
        verdict = "INCOMPLETE" if incomplete else "OPEN"
    else:
        verdict = "COMPLETE"
    return {
        "scope": "LAB_ACTIVITY",
        "source": body.get("source"),
        "coverage": body.get("coverage"),
        "attention_complete": attention is True,
        "truncated": truncated,
        "next_cursor": cursor,
        "unknown": unknown,
        "issues": recorded_issues,
        "native_network": native,
        "gaps": gaps,
        "verdict": verdict,
        "recover": False,
        "dispatch": False,
        "absence_certified": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = classify(load_json(args.receipt))
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "COMPLETE" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
