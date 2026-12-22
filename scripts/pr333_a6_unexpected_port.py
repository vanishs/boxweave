#!/usr/bin/env python3
"""PR #333 A6 unexpected bridge port refusal and unrelated churn.

Adds a foreign veth to the owned bridge, requires Create to refuse before
a Box appears, removes the port, then proves Create succeeds. Separately
creates an unrelated Incus project and requires an existing Box start to
remain usable. Fresh keys replace the earlier run that was masked by a
leftover extra address on the owned bridge.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    NAME_A,
    RECEIPT,
    listed_boxes,
    op,
)

BRIDGE = "incusbr-1001"
FOREIGN = "pr333fx0"
FOREIGN_PEER = "pr333fx1"
PROBE_NAME = "pr333-a6-probe"
CHURN_PROJECT = "pr333-unrelated"
STAMP = "20261220b"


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


def gateway_addrs() -> str:
    return subprocess.check_output(["ip", "-br", "addr", "show", BRIDGE], text=True).strip()


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a6_unexpected_port.py --exact-installed-lab")
    print("A6_BRIDGE", gateway_addrs(), flush=True)
    token = token_from_receipt(RECEIPT)
    before = ports()
    print("A6_PORTS_BEFORE", before, flush=True)
    add_foreign()
    try:
        during = ports()
        print("A6_PORTS_FOREIGN", during, flush=True)
        if FOREIGN not in during:
            raise SystemExit("foreign port was not attached")
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            refused = False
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
                        "idempotency_key": f"pr333-a6-create-foreign-{STAMP}",
                        "work_ref": "pr333-a6",
                    },
                ).structured
                done = client.poll_operation(reply["operation_id"], seconds=180)
                print("A6_CREATE_FOREIGN", done["operation_id"], done["state"], flush=True)
                if done["state"] == "SUCCEEDED":
                    raise SystemExit("create succeeded while a foreign bridge port was present")
                refused = True
            except MCPToolError as exc:
                print("A6_CREATE_REFUSED", type(exc).__name__, flush=True)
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
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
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
            f"pr333-a6-create-clean-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6-ready-clean-{STAMP}",
        )
        subprocess.run(["incus", "project", "delete", CHURN_PROJECT], check=False)
        subprocess.check_call(["incus", "project", "create", CHURN_PROJECT])
        try:
            a = listed_boxes(client)[NAME_A]["box_id"]
            op(client, "box_start", {"box_id": a, "mode": "restart"}, f"pr333-a6-restart-a-churn-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a6-ready-a-churn-{STAMP}",
            )
        finally:
            subprocess.run(["incus", "project", "delete", CHURN_PROJECT], check=False)
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6-stop-probe-{STAMP}")
        op(client, "box_delete", {"box_id": box_id}, f"pr333-a6-delete-probe-{STAMP}")
        print("PR333_A6_UNEXPECTED_PORT=PASS", flush=True)


if __name__ == "__main__":
    main()
