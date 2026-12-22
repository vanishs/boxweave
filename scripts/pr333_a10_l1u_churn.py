#!/usr/bin/env python3
"""Stop/start the owned A10 L2 guest on pr333-a10-l1u through inner MCP.

Does not print tokens. Does not delete guests.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a10.receipt")
NAME = "pr333-a10-g1"
STAMP = "20261221b"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a10")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a10_l1u_churn.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        found = None
        cursor = ""
        for _ in range(20):
            args = {"limit": 50}
            if cursor:
                args["cursor"] = cursor
            page = client.call("box_list", args).structured
            for box in page.get("boxes") or []:
                if box.get("name") == NAME:
                    found = box
            cursor = page.get("next_cursor") or ""
            if not cursor:
                break
        if not found:
            raise SystemExit("owned guest missing")
        ident = found.get("box_uuid") or found.get("box_id")
        before = client.call("box_get", {"box_id": ident}).structured["box"]
        print("A10_CHURN_BEFORE", ident, before.get("native_state"), flush=True)
        op(client, "box_stop", {"box_id": ident}, f"pr333-a10-foreign-churn-stop-{STAMP}")
        op(client, "box_start", {"box_id": ident}, f"pr333-a10-foreign-churn-start-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-foreign-churn-ready-{STAMP}",
        )
        after = client.call("box_get", {"box_id": ident}).structured["box"]
        print("A10_CHURN_AFTER", after.get("box_id") or after.get("box_uuid"), after.get("native_state"), flush=True)
        if (before.get("box_id") or before.get("box_uuid")) != (after.get("box_id") or after.get("box_uuid")):
            raise SystemExit("owned UUID changed across foreign churn")
        print("PR333_A10_L1U_CHURN=PASS", flush=True)


if __name__ == "__main__":
    main()
