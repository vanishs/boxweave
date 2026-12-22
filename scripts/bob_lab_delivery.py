#!/usr/bin/env python3
"""Plan exclusive delivery of one reviewed file and verify the guest receipt."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from bob_lab_identity import DIGEST, MODE, file_digest

APPLY_LIMIT = 65536
SCOPE = "LAB_DELIVERY_PLAN"


def absolute_path(path):
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("canonical absolute path required")
    return path


def plan_delivery(source, destination, mode, *, apply_limit=APPLY_LIMIT,
                 copy_from=None):
    source = absolute_path(source)
    destination = absolute_path(destination)
    if not MODE.fullmatch(mode):
        raise ValueError("expected mode must be a four-digit octal such as 0755")
    if type(apply_limit) is not int or apply_limit < 1:
        raise ValueError("apply limit must be a positive integer")
    record = file_digest(source)
    if copy_from is not None:
        copy_from = absolute_path(copy_from)
        if str(copy_from) == str(destination):
            raise ValueError("copy source and destination must differ")
        route = "COPY"
    elif record["size"] <= apply_limit:
        route = "APPLY"
    else:
        route = "TRANSFER"
    return {
        "scope": SCOPE,
        "source": record,
        "destination": str(destination),
        "mode": mode,
        "mode_adjust": record["mode"] != mode,
        "apply_limit": apply_limit,
        "route": route,
        "copy_from": str(copy_from) if copy_from is not None else None,
        "guest_identity": [
            "python3", "scripts/bob_lab_identity.py",
            "--file", str(destination),
            "--expect-sha256", record["sha256"],
            "--expect-mode", mode,
        ],
    }


def followup_delivery(plan, receipt, *, copy_available=False):
    if plan.get("scope") != SCOPE:
        raise ValueError("delivery plan required")
    if not isinstance(receipt, dict):
        raise ValueError("JSON object required")
    code = receipt.get("code") or receipt.get("error_class")
    if code not in {"INVALID_INPUT", "NOT_ADMITTED"}:
        raise ValueError("apply or admission refusal required")
    next_route = None
    if plan.get("route") == "APPLY":
        next_route = "COPY" if copy_available else "TRANSFER"
    elif plan.get("route") == "TRANSFER" and copy_available:
        next_route = "COPY"
    return {
        "scope": "LAB_DELIVERY_FOLLOWUP",
        "action": "STOP_ORIGINAL",
        "reason": code,
        "original_route": plan.get("route"),
        "next_logical_route": next_route,
        "retry_original": False,
        "change_original_transport": False,
        "dispatch": False,
    }


def write_plan(plan, output):
    output = absolute_path(output)
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(plan, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return plan


def load_json(path):
    path = absolute_path(path)
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def guest_record(receipt, destination):
    if receipt.get("scope") == "LAB_IDENTITY_OBSERVATION" or receipt.get("files"):
        for row in receipt.get("files") or []:
            if row.get("path") == destination:
                return row
        raise ValueError("identity report missing destination file")
    if receipt.get("path") == destination and DIGEST.fullmatch(str(receipt.get("sha256", ""))):
        return {
            "path": destination,
            "sha256": receipt["sha256"],
            "size": receipt.get("size"),
            "mode": receipt.get("mode") if MODE.fullmatch(str(receipt.get("mode") or "")) else None,
            "complete": receipt.get("complete"),
        }
    raise ValueError("guest identity or file-read digest required")


def verify_delivery(plan, receipt):
    if plan.get("scope") != SCOPE:
        raise ValueError("delivery plan required")
    destination = plan["destination"]
    record = guest_record(receipt, destination)
    mismatches = []
    if record.get("sha256") != plan["source"]["sha256"]:
        mismatches.append("sha256")
    if record.get("size") not in (None, plan["source"]["size"]):
        mismatches.append("size")
    if record.get("mode") not in (None, plan["mode"]):
        mismatches.append("mode")
    if record.get("complete") is False:
        mismatches.append("complete")
    if record.get("mode") is None and "mode" not in mismatches:
        mismatches.append("mode")
    bytes_match = "sha256" not in mismatches and "size" not in mismatches and "complete" not in mismatches
    if not mismatches:
        next_action = "DONE"
    elif bytes_match and mismatches == ["mode"]:
        next_action = "CHMOD_THEN_REVERIFY"
    else:
        next_action = "STOP_MISMATCH"
    return {
        "scope": "LAB_DELIVERY_CHECK",
        "destination": destination,
        "route": plan["route"],
        "expected_sha256": plan["source"]["sha256"],
        "expected_mode": plan["mode"],
        "guest": record,
        "mismatches": mismatches,
        "verdict": "MATCH" if not mismatches else "MISMATCH",
        "next_action": next_action,
        "reupload": False,
        "chmod": (
            ["chmod", plan["mode"][1:], plan["destination"]]
            if next_action == "CHMOD_THEN_REVERIFY" else None
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--file", type=Path, required=True)
    plan.add_argument("--destination", type=Path, required=True)
    plan.add_argument("--mode", required=True)
    plan.add_argument("--apply-limit", type=int, default=APPLY_LIMIT)
    plan.add_argument("--copy-from", type=Path)
    plan.add_argument("--output", type=Path, required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--plan", type=Path, required=True)
    verify.add_argument("--receipt", type=Path, required=True)
    follow = sub.add_parser("followup")
    follow.add_argument("--plan", type=Path, required=True)
    follow.add_argument("--receipt", type=Path, required=True)
    follow.add_argument("--copy-available", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "plan":
            written = write_plan(
                plan_delivery(args.file, args.destination, args.mode,
                              apply_limit=args.apply_limit,
                              copy_from=args.copy_from),
                args.output)
            print(json.dumps(written, indent=2, sort_keys=True))
            return 0
        if args.action == "followup":
            result = followup_delivery(
                load_json(args.plan), load_json(args.receipt),
                copy_available=args.copy_available)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 1
        result = verify_delivery(load_json(args.plan), load_json(args.receipt))
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "MATCH" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
