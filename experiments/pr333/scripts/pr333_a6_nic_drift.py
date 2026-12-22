#!/usr/bin/env python3
"""PR #333 A6 NIC, VLAN and address drift refusals.

Stops a disposable probe Box, mutates its native NIC, and requires Start
to refuse without silently adopting the drifted identity. Restores the
original NIC afterwards.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import RECEIPT, listed_boxes, op  # noqa: E402

PROBE = "pr333-a6-drift"
PROJECT = "user-1001"
STAMP = "20261220e"


def incus(*args: str) -> str:
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a6_nic_drift.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if PROBE in boxes:
            existing = boxes[PROBE]["box_id"]
            op(client, "box_stop", {"box_id": existing}, f"pr333-a6d-stop-old-{STAMP}")
            op(client, "box_delete", {"box_id": existing}, f"pr333-a6d-del-old-{STAMP}")
        created = op(
            client,
            "box_create",
            {
                "name": PROBE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": "local:boxweave-ubuntu-24.04",
                "internet": False,
                "start": True,
            },
            f"pr333-a6d-create-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6d-ready-{STAMP}",
        )
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6d-stop-{STAMP}")
        original = incus("config", "device", "get", PROBE, "eth0", "hwaddr").strip()
        print("A6_ORIGINAL_HWADDR", original, flush=True)
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "hwaddr", "00:16:3e:aa:bb:cc"]
        )
        refused = False
        try:
            reply = client.call(
                "box_start",
                {"box_id": box_id, "idempotency_key": f"pr333-a6d-start-mac-{STAMP}", "work_ref": "pr333-a6"},
            ).structured
            done = client.poll_operation(reply["operation_id"], seconds=120)
            print("A6_START_MAC", done["operation_id"], done["state"], done.get("error_class"), flush=True)
            if done["state"] == "SUCCEEDED":
                raise SystemExit("start succeeded after MAC drift")
            refused = True
        except MCPToolError as exc:
            print("A6_START_MAC_REFUSED", type(exc).__name__, flush=True)
            refused = True
        if not refused:
            raise SystemExit("MAC drift start was not refused")
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "hwaddr", original]
        )
        vlan = subprocess.run(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "vlan=10"],
            check=False,
            text=True,
            capture_output=True,
        )
        print("A6_VLAN_SET", vlan.returncode, (vlan.stderr or vlan.stdout).strip(), flush=True)
        if vlan.returncode == 0:
            vlan_refused = False
            try:
                reply = client.call(
                    "box_start",
                    {"box_id": box_id, "idempotency_key": f"pr333-a6d-start-vlan-{STAMP}", "work_ref": "pr333-a6"},
                ).structured
                done = client.poll_operation(reply["operation_id"], seconds=120)
                print("A6_START_VLAN", done["operation_id"], done["state"], flush=True)
                if done["state"] == "SUCCEEDED":
                    raise SystemExit("start succeeded after VLAN drift")
                vlan_refused = True
            except MCPToolError as exc:
                print("A6_START_VLAN_REFUSED", type(exc).__name__, flush=True)
                vlan_refused = True
            if not vlan_refused:
                raise SystemExit("VLAN drift start was not refused")
            subprocess.check_call(
                ["incus", "--project", PROJECT, "config", "device", "unset", PROBE, "eth0", "vlan"]
            )
        else:
            print("A6_VLAN_INJECT=REFUSED_BY_PROJECT", flush=True)
        original_ip = incus("config", "device", "get", PROBE, "eth0", "ipv4.address").strip()
        print("A6_ORIGINAL_IPV4", original_ip, flush=True)
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "ipv4.address=10.119.8.251"]
        )
        ip_refused = False
        try:
            reply = client.call(
                "box_start",
                {"box_id": box_id, "idempotency_key": f"pr333-a6d-start-ip-{STAMP}", "work_ref": "pr333-a6"},
            ).structured
            done = client.poll_operation(reply["operation_id"], seconds=120)
            print("A6_START_IP", done["operation_id"], done["state"], done.get("error_class"), flush=True)
            if done["state"] == "SUCCEEDED":
                raise SystemExit("start succeeded after IPv4 drift")
            ip_refused = True
        except MCPToolError as exc:
            print("A6_START_IP_REFUSED", type(exc).__name__, flush=True)
            ip_refused = True
        if not ip_refused:
            raise SystemExit("IPv4 drift start was not refused")
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", f"ipv4.address={original_ip}"]
        )
        op(client, "box_start", {"box_id": box_id}, f"pr333-a6d-start-restored-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6d-ready-restored-{STAMP}",
        )
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6d-stop-clean-{STAMP}")
        op(client, "box_delete", {"box_id": box_id}, f"pr333-a6d-del-clean-{STAMP}")
        print("PR333_A6_NIC_DRIFT=PASS", flush=True)


if __name__ == "__main__":
    main()
