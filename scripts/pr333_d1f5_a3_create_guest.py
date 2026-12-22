#!/usr/bin/env python3
"""Create the d1f5 A3 public-WAN guest and sibling on a reviewed installed lab."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a3-public.receipt"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5w"
GUESTS = ("pr333-d1f5-a3wg", "pr333-d1f5-a3ws")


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-d1f5", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a3_create_guest.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        for name in GUESTS:
            if name not in boxes:
                op(
                    client,
                    "box_create",
                    {
                        "name": name,
                        "cpu": 1,
                        "memory_mib": 512,
                        "disk_gib": 4,
                        "image": IMAGE,
                        "internet": True,
                        "start": True,
                    },
                    f"pr333-d1f5-create-{name}-{STAMP}",
                )
                boxes = listed(client)
            box_id = boxes[name]["box_id"]
            print("GUEST_ID", name, box_id, flush=True)
            op(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-d1f5-ready-{name}-{STAMP}",
            )
    print("PR333_A3_PUBLIC_GUEST=PASS", flush=True)


if __name__ == "__main__":
    main()
