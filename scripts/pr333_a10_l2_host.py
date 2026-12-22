#!/usr/bin/env python3
"""PR #333 A10 create a nesting-capable nested guest for L2.

Creates one larger guest with security.nesting on a clean installed lab.
Does not install Incus or BoxWeave. Does not print tokens.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a3.receipt")
NAME = "pr333-a10-l2"
STAMP = "20261221a"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a10")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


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
        raise SystemExit("usage: pr333_a10_l2_host.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if NAME in boxes:
            box = boxes[NAME]
            print("A10_REUSE", box.get("box_id"), box.get("native_state"), box.get("nesting"), flush=True)
            box_id = box["box_id"]
        else:
            created = op(
                client,
                "box_create",
                {
                    "name": NAME,
                    "cpu": 2,
                    "memory_mib": 4096,
                    "disk_gib": 16,
                    "image": "local:boxweave-ubuntu-24.04",
                    "internet": True,
                    "start": True,
                    "security.nesting": True,
                },
                f"pr333-a10-create-l2-{STAMP}",
            )
            box_id = created.get("box_uuid") or created.get("box_id")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-ready-l2-{STAMP}",
        )
        boxes = listed_boxes(client)
        box = boxes[NAME]
        print("A10_L2_HOST", box.get("box_id"), box.get("native_state"), "nesting", box.get("nesting"), flush=True)
        if not box.get("nesting"):
            raise SystemExit("L2 host nesting is false")
        print("PR333_A10_L2_HOST=PASS", flush=True)


if __name__ == "__main__":
    main()
