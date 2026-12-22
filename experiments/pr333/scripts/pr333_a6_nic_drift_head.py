#!/usr/bin/env python3
"""PR #333 A6 NIC and address drift refusals HEAD rebind.

Stops a disposable probe Box, mutates its native NIC, and requires Start
to refuse without silently adopting the drifted identity. Restores the
original NIC afterwards. IPv4 drift uses an address inside the owned
bridge subnet so the fixture can inject the change.
"""
from __future__ import annotations

import ipaddress
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import RECEIPT, listed_boxes, op  # noqa: E402

PROBE = "pr333-a6-drift"
PROJECT = "user-1001"
STAMP = "20261220i"


def incus(*args: str) -> str:
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True)


def drifted_ipv4(original: str) -> str:
    net = ipaddress.ip_network(
        incus("network", "get", "incusbr-1001", "ipv4.address").strip(), strict=False
    )
    orig = ipaddress.ip_address(original)
    for host in net.hosts():
        candidate = str(host)
        if candidate != original and candidate != str(net.network_address + 1):
            if ipaddress.ip_address(candidate) != orig:
                return candidate
    raise SystemExit("no in-subnet IPv4 drift candidate")


def refuse_start(client: LoopbackMCP, box_id: str, key: str, label: str) -> None:
    try:
        reply = client.call(
            "box_start",
            {"box_id": box_id, "idempotency_key": key, "work_ref": "pr333-a6"},
        ).structured
        done = client.poll_operation(reply["operation_id"], seconds=120)
        print(label, done["operation_id"], done["state"], done.get("error_class"), flush=True)
        if done["state"] == "SUCCEEDED":
            raise SystemExit(f"{label} succeeded after drift")
    except MCPToolError as exc:
        print(f"{label}_REFUSED", type(exc).__name__, flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a6_nic_drift_head.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if PROBE in boxes:
            existing = boxes[PROBE]["box_id"]
            state = str(boxes[PROBE].get("native_state") or boxes[PROBE].get("state") or "").lower()
            if state != "stopped":
                op(client, "box_stop", {"box_id": existing}, f"pr333-a6d2-stop-old-{STAMP}")
            op(client, "box_delete", {"box_id": existing}, f"pr333-a6d2-del-old-{STAMP}")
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
            f"pr333-a6d2-create-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6d2-ready-{STAMP}",
        )
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6d2-stop-{STAMP}")
        original = incus("config", "device", "get", PROBE, "eth0", "hwaddr").strip()
        print("A6_ORIGINAL_HWADDR", original, flush=True)
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "hwaddr=00:16:3e:aa:bb:cc"]
        )
        refuse_start(client, box_id, f"pr333-a6d2-start-mac-{STAMP}", "A6_START_MAC")
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", f"hwaddr={original}"]
        )
        vlan = subprocess.run(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "vlan=10"],
            check=False,
            text=True,
            capture_output=True,
        )
        print("A6_VLAN_SET", vlan.returncode, (vlan.stderr or vlan.stdout).strip(), flush=True)
        if vlan.returncode == 0:
            refuse_start(client, box_id, f"pr333-a6d2-start-vlan-{STAMP}", "A6_START_VLAN")
            subprocess.check_call(
                ["incus", "--project", PROJECT, "config", "device", "unset", PROBE, "eth0", "vlan"]
            )
        else:
            print("A6_VLAN_INJECT=REFUSED_BY_PROJECT", flush=True)
        original_ip = incus("config", "device", "get", PROBE, "eth0", "ipv4.address").strip()
        print("A6_ORIGINAL_IPV4", original_ip, flush=True)
        drift_ip = drifted_ipv4(original_ip)
        print("A6_DRIFT_IPV4", drift_ip, flush=True)
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", f"ipv4.address={drift_ip}"]
        )
        refuse_start(client, box_id, f"pr333-a6d2-start-ip-{STAMP}", "A6_START_IP")
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", f"ipv4.address={original_ip}"]
        )
        op(client, "box_start", {"box_id": box_id}, f"pr333-a6d2-start-restored-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6d2-ready-restored-{STAMP}",
        )
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6d2-stop-clean-{STAMP}")
        op(client, "box_delete", {"box_id": box_id}, f"pr333-a6d2-del-clean-{STAMP}")
        print("PR333_A6_NIC_DRIFT=PASS", flush=True)


if __name__ == "__main__":
    main()
