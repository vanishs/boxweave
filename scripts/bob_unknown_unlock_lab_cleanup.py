#!/usr/bin/env python3
"""Delete leftover nested unlock lab Boxes and confirmed forwards.

Uses the installed inner controller. Never prints a token. Stops each owned
Box before Delete, and removes confirmed forwards first so Delete is not
blocked by a live publication.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from bob_unknown_unlock_nested import call_ok, cleanup_box, refuse, require_succeeded, wait_operation
from mcp_testkit import LoopbackMCP, token_from_receipt, token_receipt_id


def pages(client, name, key):
    items = []
    cursor = ""
    while True:
        arguments = {"limit": 50}
        if cursor:
            arguments["cursor"] = cursor
        payload = call_ok(client, name, arguments)
        page = payload.get("page") or payload
        chunk = page.get(key) or page.get("boxes") or page.get("forwards") or []
        if chunk:
            items.extend(chunk)
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return items


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-installed-lab", action="store_true", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        refuse("root required")
    if not args.receipt.is_absolute():
        refuse("canonical absolute receipt path required")
    token_id = token_receipt_id(args.receipt)
    token = token_from_receipt(args.receipt)
    deleted_forwards = []
    deleted_boxes = []
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        forwards = pages(client, "endpoint_forward_list", "forwards")
        for index, row in enumerate(forwards):
            state = row.get("state")
            forward_id = row.get("forward_id") or row.get("id")
            box_id = row.get("box_uuid") or row.get("box_id")
            if state != "CONFIRMED" or not forward_id or not box_id:
                continue
            deleted = wait_operation(client, call_ok(client, "endpoint_forward_delete", {
                "forward_id": forward_id,
                "idempotency_key": "unknown-unlock-cleanup-fwd-%s-%02d" % (args.run_id, index),
            })["operation_id"], 120)
            require_succeeded(deleted, "delete forward " + forward_id)
            deleted_forwards.append(forward_id)
        boxes = pages(client, "box_list", "boxes")
        for index, row in enumerate(boxes):
            box_id = row.get("box_uuid") or row.get("box_id") or row.get("id")
            if not box_id:
                continue
            cleanup_box(client, box_id, "unknown-unlock-cleanup-box-%s-%02d" % (args.run_id, index))
            deleted_boxes.append(box_id)
    report = {
        "scope": "UNKNOWN_UNLOCK_LAB_CLEANUP",
        "token_id": token_id,
        "deleted_forwards": deleted_forwards,
        "deleted_boxes": deleted_boxes,
        "verdict": "PASS",
    }
    dumped = json.dumps(report, indent=2, sort_keys=True)
    if token in dumped:
        refuse("refusing to print a token")
    print(dumped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
