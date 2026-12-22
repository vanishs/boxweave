#!/usr/bin/env python3
"""PR #333 A10 prepare Incus on the nesting L2 host guest.

Delivers the reviewed nested-host setup script into pr333-a10-l2 and runs
it. Does not install BoxWeave. Does not print tokens.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a3.receipt")
SETUP = Path("/root/pr333/pr333_nested_host_setup.sh")
NAME = "pr333-a10-l2"
STAMP = "20261221a"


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
        raise SystemExit("usage: pr333_a10_l2_setup.py --exact-installed-lab")
    if not SETUP.is_file():
        raise SystemExit("nested host setup script missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if NAME not in boxes:
            raise SystemExit("L2 host missing")
        box_id = boxes[NAME]["box_id"]
        print("A10_L2", box_id, boxes[NAME].get("native_state"), "nesting", boxes[NAME].get("nesting"), flush=True)
        op(
            client,
            "box_file_apply",
            {
                "box_id": box_id,
                "mode": "mkdir",
                "path": "/root/pr333",
            },
            f"pr333-a10-l2-mkdir-{STAMP}",
        )
        op(
            client,
            "box_file_apply",
            {
                "box_id": box_id,
                "mode": "create",
                "path": "/root/pr333/pr333_nested_host_setup.sh",
                "permissions": 493,
                "content_text": SETUP.read_text(),
            },
            f"pr333-a10-l2-setup-script-{STAMP}",
        )
        done = op(
            client,
            "box_exec",
            {
                "box_id": box_id,
                "argv": ["sh", "/root/pr333/pr333_nested_host_setup.sh", "--exact-nesting-host"],
                "timeout_ms": 180000,
            },
            f"pr333-a10-l2-setup-run-{STAMP}",
        )
        out = client.operation_output(done["operation_id"])
        print(out.get("stdout") or "", flush=True)
        if int(out.get("exit_code", -1)) != 0:
            raise SystemExit(f"L2 setup exit {out.get('exit_code')}")
        if "PR333_NESTED_HOST_SETUP=PASS" not in (out.get("stdout") or ""):
            raise SystemExit("L2 setup did not report PASS")
        print("PR333_A10_L2_SETUP=PASS", flush=True)


if __name__ == "__main__":
    main()
