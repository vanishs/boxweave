#!/usr/bin/env python3
"""PR #333 A6 unexpected bridge port refusal on the 944dfc79 installed lab.

Adds a foreign veth to the owned bridge, requires Create to refuse before
a Box appears, removes the port, then proves Create succeeds. Separately
creates an unrelated Incus project and requires an existing Box restart to
remain usable. Does not change project VLAN policy.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a10.receipt"
BRIDGE = "incusbr-1001"
FOREIGN = "pr333fx0"
FOREIGN_PEER = "pr333fx1"
KEEP_NAME = "pr333-a6-keep"
PROBE_NAME = "pr333-a6-probe"
CHURN_PROJECT = "pr333-unrelated"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261221p"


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a6")).structured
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


def ensure_keep(client: LoopbackMCP) -> str:
    boxes = listed_boxes(client)
    if KEEP_NAME in boxes:
        return box_id(boxes[KEEP_NAME])
    created = op(
        client,
        "box_create",
        {
            "name": KEEP_NAME,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": False,
            "start": True,
        },
        f"pr333-a6p-keep-create-{STAMP}",
    )
    keep_id = created.get("box_uuid") or created.get("box_id") or box_id(listed_boxes(client)[KEEP_NAME])
    op(
        client,
        "box_wait_ready",
        {"box_id": keep_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a6p-keep-ready-{STAMP}",
    )
    return keep_id


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a6_unexpected_port_944d.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    print("A6_PORTS_BEFORE", ports(), flush=True)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        keep_id = ensure_keep(client)
        print("A6_KEEP_ID", keep_id, flush=True)
        if PROBE_NAME in listed_boxes(client):
            raise SystemExit("probe already exists; refuse recreate")
        add_foreign()
        try:
            during = ports()
            print("A6_PORTS_FOREIGN", during, flush=True)
            if FOREIGN not in during:
                raise SystemExit("foreign port was not attached")
            refused = False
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
                        "idempotency_key": f"pr333-a6p-create-foreign-{STAMP}",
                        "work_ref": "pr333-a6",
                    },
                ).structured
                done = client.poll_operation(reply["operation_id"], seconds=180)
                print("A6_CREATE_FOREIGN", done["operation_id"], done["state"], done.get("error_class"), flush=True)
                if done["state"] == "SUCCEEDED":
                    raise SystemExit("create succeeded while a foreign bridge port was present")
                refused = True
            except MCPToolError as exc:
                print("A6_CREATE_REFUSED", type(exc).__name__, str(exc)[:300], flush=True)
                refused = True
            boxes = listed_boxes(client)
            if PROBE_NAME in boxes:
                raise SystemExit(f"probe Box appeared after foreign-port create: {boxes[PROBE_NAME]}")
            if not refused:
                raise SystemExit("create was not refused")
        finally:
            remove_foreign()
        after = ports()
        print("A6_PORTS_AFTER", after, flush=True)
        if FOREIGN in after:
            raise SystemExit("foreign port remained after cleanup")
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
            f"pr333-a6p-create-clean-{STAMP}",
        )
        probe_id = created.get("box_uuid") or created.get("box_id") or box_id(listed_boxes(client)[PROBE_NAME])
        op(
            client,
            "box_wait_ready",
            {"box_id": probe_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6p-ready-clean-{STAMP}",
        )
        subprocess.run(["incus", "project", "delete", CHURN_PROJECT], check=False)
        subprocess.check_call(["incus", "project", "create", CHURN_PROJECT])
        try:
            op(client, "box_start", {"box_id": keep_id, "mode": "restart"}, f"pr333-a6p-restart-keep-churn-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": keep_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a6p-ready-keep-churn-{STAMP}",
            )
        finally:
            subprocess.run(["incus", "project", "delete", CHURN_PROJECT], check=False)
        op(client, "box_stop", {"box_id": probe_id}, f"pr333-a6p-stop-probe-{STAMP}")
        op(client, "box_delete", {"box_id": probe_id}, f"pr333-a6p-delete-probe-{STAMP}")
        op(client, "box_stop", {"box_id": keep_id}, f"pr333-a6p-stop-keep-{STAMP}")
        op(client, "box_delete", {"box_id": keep_id}, f"pr333-a6p-delete-keep-{STAMP}")
        print("PR333_A6_UNEXPECTED_PORT=PASS", flush=True)


if __name__ == "__main__":
    main()
