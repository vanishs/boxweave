#!/usr/bin/env python3
"""Write a bounded evidence pack. PASS requires matching identity and guest success."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

SHA = re.compile(r"[0-9a-f]{40}")
BOX = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
OID = re.compile(r"[0-9a-f]{32}")
CLAIMS = frozenset({"PASS", "FAIL", "OPEN", "BLOCKED"})


def load_json(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def operation_state(receipt):
    if isinstance(receipt.get("operation"), dict):
        return receipt["operation"].get("state"), receipt.get("operation_id") or receipt["operation"].get("operation_id")
    return receipt.get("state"), receipt.get("operation_id")


def pack(*, item, commit, box_id, operation_id, guest_exit, identity, operation,
         claimed=None):
    if not item or len(item) > 64:
        raise ValueError("bounded item name required")
    if not SHA.fullmatch(commit):
        raise ValueError("exact source commit required")
    if not BOX.fullmatch(box_id):
        raise ValueError("owned Box UUID required")
    if not OID.fullmatch(operation_id):
        raise ValueError("exact original ID required")
    if type(guest_exit) is not int:
        raise ValueError("guest exit code required")
    if claimed is not None and claimed not in CLAIMS:
        raise ValueError("claimed verdict must be PASS, FAIL, OPEN or BLOCKED")
    state, oid = operation_state(operation)
    if oid not in (None, operation_id):
        raise ValueError("original operation mismatch")
    gaps = []
    if identity.get("verdict") != "MATCH":
        gaps.append("identity")
    if state == "UNKNOWN":
        gaps.append("unknown")
    elif state != "SUCCEEDED":
        gaps.append("operation")
    if guest_exit != 0:
        gaps.append("guest_exit")
    if (identity.get("checkout") or {}).get("commit") not in (None, commit):
        gaps.append("commit")
    supported = "PASS" if not gaps else ("BLOCKED" if "unknown" in gaps else "OPEN")
    if claimed == "PASS" and supported != "PASS":
        verdict = "OPEN"
        gaps.append("claimed_pass")
    elif claimed in {"FAIL", "OPEN", "BLOCKED"}:
        verdict = claimed
    else:
        verdict = supported
    markdown = "\n".join([
        f"# {item}",
        "",
        f"- verdict: {verdict}",
        f"- commit: `{commit}`",
        f"- box_id: `{box_id}`",
        f"- operation_id: `{operation_id}`",
        f"- operation_state: {state}",
        f"- guest_exit: {guest_exit}",
        f"- identity: {identity.get('verdict')}",
        f"- gaps: {', '.join(gaps) if gaps else 'none'}",
        "",
    ])
    return {
        "scope": "LAB_EVIDENCE_PACK",
        "item": item,
        "commit": commit,
        "box_id": box_id,
        "operation_id": operation_id,
        "operation_state": state,
        "guest_exit": guest_exit,
        "identity_verdict": identity.get("verdict"),
        "gaps": gaps,
        "verdict": verdict,
        "markdown": markdown,
    }


def write_output(path, text):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute output path required")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--box-id", required=True)
    parser.add_argument("--operation-id", required=True)
    parser.add_argument("--guest-exit", type=int, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--operation", type=Path, required=True)
    parser.add_argument("--claimed")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = pack(
            item=args.item, commit=args.commit, box_id=args.box_id,
            operation_id=args.operation_id, guest_exit=args.guest_exit,
            identity=load_json(args.identity),
            operation=load_json(args.operation),
            claimed=args.claimed)
        if args.output is not None:
            write_output(args.output, result["markdown"])
        print(json.dumps({k: v for k, v in result.items() if k != "markdown"},
                         indent=2, sort_keys=True))
        print(result["markdown"], end="")
        if args.claimed == "PASS" and result["verdict"] != "PASS":
            return 1
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
