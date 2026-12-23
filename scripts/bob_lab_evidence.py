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
DIGEST = re.compile(r"[0-9a-f]{64}")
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


def pack(*, item, commit, box_id, operation_id, guest_exit, identity, operation,
         claimed=None, product_head=None, installed_commit=None,
         hosted_digest=None, installed_digest=None):
    if not item or len(item) > 64:
        raise ValueError("bounded item name required")
    if not SHA.fullmatch(commit):
        raise ValueError("exact source commit required")
    if product_head is not None and not SHA.fullmatch(product_head):
        raise ValueError("exact product HEAD required")
    if installed_commit is not None and not SHA.fullmatch(installed_commit):
        raise ValueError("exact installed commit required")
    if hosted_digest is not None and not DIGEST.fullmatch(hosted_digest):
        raise ValueError("hosted digest must be 64 hex characters")
    if installed_digest is not None and not DIGEST.fullmatch(installed_digest):
        raise ValueError("installed digest must be 64 hex characters")
    if not BOX.fullmatch(box_id):
        raise ValueError("owned Box UUID required")
    if not OID.fullmatch(operation_id):
        raise ValueError("exact original ID required")
    if type(guest_exit) is not int:
        raise ValueError("guest exit code required")
    if claimed is not None and claimed not in CLAIMS:
        raise ValueError("claimed verdict must be PASS, FAIL, OPEN or BLOCKED")
    op = operation.get("operation", operation)
    if (not isinstance(op, dict) or op.get("operation_id") != operation_id
            or operation.get("operation_id", operation_id) != operation_id):
        raise ValueError("original operation mismatch")
    state = op.get("state")
    if op.get("box_uuid", box_id) != box_id or op.get("box_id", box_id) != box_id:
        raise ValueError("original Box mismatch")
    expected_commit = installed_commit or commit
    if installed_commit is not None and product_head is None:
        product_head = commit if commit != installed_commit else installed_commit
    if installed_commit is not None and commit not in {installed_commit, product_head}:
        raise ValueError("evidence commit must be the installed commit or product HEAD")
    gaps = []
    if operation.get("isError") is True:
        gaps.append("mcp_error")
    for source in (op, operation.get("diagnostic", {})):
        if not isinstance(source, dict):
            raise ValueError("invalid operation diagnostic")
        recorded = source.get("guest_exit_code", guest_exit)
        if type(recorded) is not int or recorded != guest_exit:
            gaps.append("guest_exit_mismatch")
            break
    if identity.get("verdict") != "MATCH":
        gaps.append("identity")
    if state == "UNKNOWN":
        gaps.append("unknown")
    elif state != "SUCCEEDED":
        gaps.append("operation")
    if guest_exit != 0:
        gaps.append("guest_exit")
    checkout_commit = (identity.get("checkout") or {}).get("commit")
    binary_commit = ((identity.get("binary") or {}).get("build_info") or {}).get("commit")
    if checkout_commit not in (None, expected_commit):
        gaps.append("commit")
    if binary_commit not in (None, expected_commit):
        gaps.append("build_commit")
    identity_digest = (identity.get("binary") or {}).get("sha256")
    if installed_digest is not None and identity_digest not in (None, installed_digest):
        gaps.append("installed_digest")
    if hosted_digest is not None:
        if installed_digest is None:
            gaps.append("hosted_digest_is_not_lab_identity")
        elif hosted_digest == installed_digest:
            gaps.append("hosted_digest_equals_installed")
        if identity_digest == hosted_digest and identity_digest != installed_digest:
            gaps.append("hosted_digest_used_as_lab")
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
        f"- product_head: `{product_head or commit}`",
        f"- installed_commit: `{installed_commit or commit}`",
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
        "product_head": product_head or commit,
        "installed_commit": installed_commit or commit,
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
    parser.add_argument("--product-head")
    parser.add_argument("--installed-commit")
    parser.add_argument("--hosted-digest")
    parser.add_argument("--installed-digest")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = pack(
            item=args.item, commit=args.commit, box_id=args.box_id,
            operation_id=args.operation_id, guest_exit=args.guest_exit,
            identity=load_json(args.identity),
            operation=load_json(args.operation),
            claimed=args.claimed,
            product_head=args.product_head,
            installed_commit=args.installed_commit,
            hosted_digest=args.hosted_digest,
            installed_digest=args.installed_digest)
        if args.output is not None:
            write_output(args.output, result["markdown"])
        print(json.dumps({k: v for k, v in result.items() if k != "markdown"},
                         indent=2, sort_keys=True))
        print(result["markdown"], end="")
        return 0 if result["verdict"] == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
