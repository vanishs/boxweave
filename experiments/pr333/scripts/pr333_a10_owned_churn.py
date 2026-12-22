#!/usr/bin/env python3
"""PR #333 A10 stop/start one owned nested guest through the installed L1 MCP.

Used after foreign-packet setup so isolation can be rechecked across NIC
churn. Does not print tokens.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a10.receipt")
NAME = os.environ.get("PR333_A10_OWNED", "pr333-a10-g1")
STAMP = "20261221b"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a10")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a10_owned_churn.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if NAME not in boxes:
            raise SystemExit(f"missing owned guest {NAME}")
        box_id = boxes[NAME].get("box_uuid") or boxes[NAME].get("box_id")
        before = client.call("box_get", {"box_id": box_id}).structured["box"]
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a10-foreign-churn-stop-{STAMP}")
        op(client, "box_start", {"box_id": box_id}, f"pr333-a10-foreign-churn-start-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-foreign-churn-ready-{STAMP}",
        )
        after = client.call("box_get", {"box_id": box_id}).structured["box"]
        print("A10_CHURN_UUID_BEFORE", before.get("box_id"), "AFTER", after.get("box_id"), flush=True)
        if before.get("box_id") != after.get("box_id"):
            raise SystemExit("owned UUID changed across foreign churn")
        print("PR333_A10_OWNED_CHURN=PASS", flush=True)


if __name__ == "__main__":
    main()
