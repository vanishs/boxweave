#!/usr/bin/env python3
"""PR #333 A6 unexpected bridge port during Create handoff on d1f5cb76.

Starts Create, attaches a foreign veth to the owned bridge while the
original is in flight, and requires refusal or a later start refusal with
no usable Box. Removes the foreign port and proves a clean Create.
Pins the d1f5cb76 candidate. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
BRIDGE = "incusbr-1001"
FOREIGN = "pr333ho0"
FOREIGN_PEER = "pr333ho1"
PROBE_NAME = "pr333-d1f5-a6-handoff"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5a6h"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A6_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def listed_boxes(client: LoopbackMCP) -> dict:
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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a6", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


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


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a6_handoff_port.py --exact-installed-lab")
    pin()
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
                    "image": IMAGE,
                    "internet": False,
                    "start": True,
                    "idempotency_key": f"pr333-a6h-create-handoff-{STAMP}",
                    "work_ref": "pr333-a6",
                    "agent_ref": "pr333-owner",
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
        print("A6_HANDOFF_CREATE_DONE", done["operation_id"], done["state"], done.get("error_class"), flush=True)
        boxes = listed_boxes(client)
        present = PROBE_NAME in boxes
        print("A6_HANDOFF_BOX_PRESENT", present, boxes.get(PROBE_NAME), flush=True)
        usable = False
        if present and done["state"] == "SUCCEEDED":
            probe_id = box_id(boxes[PROBE_NAME])
            try:
                ready = client.call(
                    "box_wait_ready",
                    {
                        "box_id": probe_id,
                        "timeout_seconds": 30,
                        "checks": ["running", "exec", "ipv4"],
                        "idempotency_key": f"pr333-a6h-handoff-ready-{STAMP}",
                        "work_ref": "pr333-a6",
                        "agent_ref": "pr333-owner",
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
            probe_id = box_id(boxes[PROBE_NAME])
            status = (boxes[PROBE_NAME].get("status") or boxes[PROBE_NAME].get("native_state") or "").lower()
            if status == "running":
                op(client, "box_stop", {"box_id": probe_id}, f"pr333-a6h-handoff-stop-dirty-{STAMP}")
            op(client, "box_delete", {"box_id": probe_id}, f"pr333-a6h-handoff-delete-dirty-{STAMP}")
        created = op(
            client,
            "box_create",
            {
                "name": PROBE_NAME,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": False,
                "start": True,
            },
            f"pr333-a6h-create-handoff-clean-{STAMP}",
        )
        probe_id = created.get("box_uuid") or created.get("box_id") or box_id(listed_boxes(client)[PROBE_NAME])
        op(
            client,
            "box_wait_ready",
            {"box_id": probe_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6h-ready-handoff-clean-{STAMP}",
        )
        op(client, "box_stop", {"box_id": probe_id}, f"pr333-a6h-stop-handoff-clean-{STAMP}")
        op(client, "box_delete", {"box_id": probe_id}, f"pr333-a6h-delete-handoff-clean-{STAMP}")
        print("PR333_A6_HANDOFF_PORT=PASS", flush=True)


if __name__ == "__main__":
    main()
