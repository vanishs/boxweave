#!/usr/bin/env python3
"""PR #333 A6 unexpected bridge port during Create handoff.

Starts Create, attaches a foreign veth to the owned bridge while the
original is in flight, and requires refusal or a later start refusal with
no usable Box. Removes the foreign port and proves a clean Create.
Does not print tokens.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import RECEIPT, listed_boxes, op  # noqa: E402

BRIDGE = "incusbr-1001"
FOREIGN = "pr333ho0"
FOREIGN_PEER = "pr333ho1"
PROBE_NAME = "pr333-a6-handoff"
STAMP = "20261221a"


def ports() -> list[str]:
    return sorted(os.listdir(f"/sys/class/net/{BRIDGE}/brif"))


def add_foreign() -> None:
    subprocess.run(["ip", "link", "del", FOREIGN], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call(["ip", "link", "add", FOREIGN, "type", "veth", "peer", "name", FOREIGN_PEER])
    subprocess.check_call(["ip", "link", "set", FOREIGN, "master", BRIDGE])
    subprocess.check_call(["ip", "link", "set", FOREIGN, "up"])
    subprocess.check_call(["ip", "link", "set", FOREIGN_PEER, "up"])


def remove_foreign() -> None:
    subprocess.run(["ip", "link", "del", FOREIGN], check=False)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a6_handoff_port.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    print("A6_HANDOFF_PORTS_BEFORE", ports(), flush=True)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if PROBE_NAME in boxes:
            raise SystemExit(f"handoff probe already present: {boxes[PROBE_NAME]}")
        try:
            reply = client.call(
                "box_create",
                {
                    "name": PROBE_NAME,
                    "cpu": 1,
                    "memory_mib": 512,
                    "disk_gib": 4,
                    "image": "local:boxweave-ubuntu-24.04",
                    "internet": True,
                    "start": True,
                    "idempotency_key": f"pr333-a6-create-handoff-{STAMP}",
                    "work_ref": "pr333-a6",
                },
            ).structured
        except MCPToolError as exc:
            raise SystemExit(f"create was refused before handoff inject: {exc}") from exc
        op_id = reply["operation_id"]
        print("A6_HANDOFF_CREATE", op_id, reply.get("state"), flush=True)
        add_foreign()
        print("A6_HANDOFF_PORTS_DURING", ports(), flush=True)
        if FOREIGN not in ports():
            raise SystemExit("foreign port was not attached during handoff")
        done = client.poll_operation(op_id, seconds=180)
        print("A6_HANDOFF_CREATE_DONE", done["operation_id"], done["state"], flush=True)
        boxes = listed_boxes(client)
        present = PROBE_NAME in boxes
        print("A6_HANDOFF_BOX_PRESENT", present, boxes.get(PROBE_NAME), flush=True)
        usable = False
        if present and done["state"] == "SUCCEEDED":
            box_id = boxes[PROBE_NAME].get("box_uuid") or boxes[PROBE_NAME].get("box_id")
            try:
                ready = client.call(
                    "box_wait_ready",
                    {
                        "box_id": box_id,
                        "timeout_seconds": 30,
                        "checks": ["running", "exec", "ipv4"],
                        "idempotency_key": f"pr333-a6-handoff-ready-{STAMP}",
                        "work_ref": "pr333-a6",
                    },
                ).structured
                waited = client.poll_operation(ready["operation_id"], seconds=60)
                print("A6_HANDOFF_READY", waited["operation_id"], waited["state"], flush=True)
                usable = waited["state"] == "SUCCEEDED"
            except MCPToolError as exc:
                print("A6_HANDOFF_READY_REFUSED", type(exc).__name__, flush=True)
        if usable:
            raise SystemExit("Box became usable while a foreign bridge port was present during handoff")
        if done["state"] == "SUCCEEDED" and present:
            print("A6_HANDOFF_CREATE_SUCCEEDED_BUT_UNUSABLE", flush=True)
        elif done["state"] != "SUCCEEDED":
            print("A6_HANDOFF_CREATE_REFUSED_OR_FAILED", done["state"], flush=True)
        else:
            print("A6_HANDOFF_NO_BOX", flush=True)
    remove_foreign()
    after = ports()
    print("A6_HANDOFF_PORTS_AFTER", after, flush=True)
    if FOREIGN in after:
        raise SystemExit("foreign port remained after cleanup")
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if PROBE_NAME in boxes:
            box_id = boxes[PROBE_NAME].get("box_uuid") or boxes[PROBE_NAME].get("box_id")
            op(client, "box_stop", {"box_id": box_id}, f"pr333-a6-handoff-stop-dirty-{STAMP}")
            op(client, "box_delete", {"box_id": box_id}, f"pr333-a6-handoff-delete-dirty-{STAMP}")
        created = op(
            client,
            "box_create",
            {
                "name": PROBE_NAME,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": "local:boxweave-ubuntu-24.04",
                "internet": True,
                "start": True,
            },
            f"pr333-a6-create-handoff-clean-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6-ready-handoff-clean-{STAMP}",
        )
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6-stop-handoff-clean-{STAMP}")
        op(client, "box_delete", {"box_id": box_id}, f"pr333-a6-delete-handoff-clean-{STAMP}")
        print("PR333_A6_HANDOFF_PORT=PASS", flush=True)


if __name__ == "__main__":
    main()
