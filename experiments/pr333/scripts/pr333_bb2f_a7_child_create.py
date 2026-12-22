#!/usr/bin/env python3
"""Create the nested A7 child controller host on the surviving parent.

The child is the only reboot target. It needs nesting, internet, and a
non-overlapping inner bridge. This helper does not install BoxWeave.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a7p.receipt")
NAME = "pr333-a7-child"
STAMP = "20261221a7c"
EXPECT_SHA = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_COMMIT = "bb2f0294562df7d4973d6b8dfe0f398ff144c61a"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a7")).structured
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
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-surviving-parent"]:
        raise SystemExit("usage: pr333_bb2f_a7_child_create.py --exact-surviving-parent")
    import hashlib
    import json
    import subprocess

    sha = hashlib.sha256(Path("/usr/local/bin/boxweave").read_bytes()).hexdigest()
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("PARENT_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("parent is not the pinned bb2f0294 candidate")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        status = client.call("host_status", {}).structured
        print("HOST_STATUS", status.get("version"), status.get("commit"), status.get("binary_sha256"), flush=True)
        boxes = listed_boxes(client)
        if NAME in boxes:
            box = boxes[NAME]
            print("A7_CHILD_REUSE", box.get("box_id"), box.get("native_state"), box.get("nesting"), flush=True)
            box_id = box["box_id"]
        else:
            created = op(
                client,
                "box_create",
                {
                    "name": NAME,
                    "cpu": 2,
                    "memory_mib": 4096,
                    "disk_gib": 24,
                    "image": "local:boxweave-ubuntu-24.04",
                    "internet": True,
                    "start": True,
                    "security.nesting": True,
                    "boot.autostart": False,
                },
                f"pr333-a7-create-child-{STAMP}",
            )
            box_id = created.get("box_uuid") or created.get("box_id")
        ready = op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a7-ready-child-{STAMP}",
        )
        print("CHILD_READY", ready["operation_id"], flush=True)
        box = listed_boxes(client)[NAME]
        print(
            "A7_CHILD",
            box.get("box_id"),
            box.get("native_state"),
            "nesting",
            box.get("nesting"),
            "internet",
            box.get("internet"),
            flush=True,
        )
        if not box.get("nesting") or box.get("internet") is not True:
            raise SystemExit("child host missing nesting or internet")
        print("PR333_A7_CHILD_CREATE=PASS", box_id, flush=True)


if __name__ == "__main__":
    main()
