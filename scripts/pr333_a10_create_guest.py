#!/usr/bin/env python3
"""Create the A10 public-WAN guest on a reviewed installed nested lab."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a10.receipt"
NAME = "pr333-a10-g1"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261221w"


def listed(client: LoopbackMCP) -> dict:
    boxes = {}
    cursor = None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for row in page.get("boxes") or page.get("items") or []:
            boxes[row.get("name")] = row
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a10", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a10_create_guest.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        if NAME not in boxes:
            op(
                client,
                "box_create",
                {
                    "name": NAME,
                    "cpu": 1,
                    "memory_mib": 512,
                    "disk_gib": 4,
                    "image": IMAGE,
                    "internet": True,
                    "start": True,
                },
                f"pr333-a10-create-guest-{STAMP}",
            )
            boxes = listed(client)
        box_id = boxes[NAME]["box_id"]
        print("GUEST_ID", box_id, flush=True)
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-ready-guest-{STAMP}",
        )
    print("PR333_A10_GUEST=PASS", flush=True)


if __name__ == "__main__":
    main()
