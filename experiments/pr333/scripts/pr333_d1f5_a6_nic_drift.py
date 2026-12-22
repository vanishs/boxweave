#!/usr/bin/env python3
"""PR #333 A6 NIC and address drift refusals on the d1f5cb76 installed lab.

Stops a disposable probe Box, mutates its native NIC, and requires Start
to refuse without silently adopting the drifted identity. Restores the
original NIC afterwards. VLAN inject is recorded only as project prevention.
Pins the d1f5cb76 candidate. Does not change project policy or print tokens.
"""
from __future__ import annotations

import ipaddress
import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
PROBE = "pr333-d1f5-a6-drift"
PROJECT = "user-1001"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5a6d"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A6_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def incus(*args: str) -> str:
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True)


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
            {"box_id": box_id, "idempotency_key": key, "work_ref": "pr333-a6", "agent_ref": "pr333-owner"},
        ).structured
        done = client.poll_operation(reply["operation_id"], seconds=120)
        print(label, done["operation_id"], done["state"], done.get("error_class"), flush=True)
        if done["state"] == "SUCCEEDED":
            raise SystemExit(f"{label} succeeded after drift")
    except MCPToolError as exc:
        print(f"{label}_REFUSED", type(exc).__name__, str(exc)[:300], flush=True)


def snapshot(label: str) -> None:
    print(f"A6_SNAPSHOT {label}", flush=True)
    local = subprocess.run(
        ["incus", "--project", PROJECT, "config", "device", "show", PROBE],
        check=False,
        text=True,
        capture_output=True,
    )
    sys.stdout.write(local.stdout or local.stderr)
    expanded = subprocess.check_output(
        ["incus", "--project", PROJECT, "config", "show", PROBE, "--expanded"],
        text=True,
    )
    for line in expanded.splitlines():
        if any(token in line.lower() for token in ("hwaddr", "vlan", "ipv4.address", "eth0")):
            print("EXPANDED", line, flush=True)
    nft = subprocess.run(["nft", "list", "tables"], check=False, text=True, capture_output=True)
    sys.stdout.write(nft.stdout)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a6_nic_drift.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if PROBE in boxes:
            raise SystemExit("probe already exists; refuse recreate")
        created = op(
            client,
            "box_create",
            {
                "name": PROBE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": False,
                "start": True,
            },
            f"pr333-a6d-create-{STAMP}",
        )
        boxes = listed_boxes(client)
        box_id = boxes[PROBE]["box_id"]
        print("PROBE_ID", box_id, flush=True)
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6d-ready-{STAMP}",
        )
        snapshot("before")
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6d-stop-{STAMP}")
        original = incus("config", "device", "get", PROBE, "eth0", "hwaddr").strip()
        print("A6_ORIGINAL_HWADDR", original, flush=True)
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "hwaddr=00:16:3e:aa:bb:cc"]
        )
        snapshot("mac-drift")
        refuse_start(client, box_id, f"pr333-a6d-start-mac-{STAMP}", "A6_START_MAC")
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
        snapshot("vlan-attempt")
        if vlan.returncode == 0:
            refuse_start(client, box_id, f"pr333-a6d-start-vlan-{STAMP}", "A6_START_VLAN")
            subprocess.check_call(
                ["incus", "--project", PROJECT, "config", "device", "unset", PROBE, "eth0", "vlan"]
            )
        else:
            print("A6_VLAN_INJECT=REFUSED_BY_PROJECT", flush=True)
        original_ip = incus("config", "device", "get", PROBE, "eth0", "ipv4.address").strip()
        print("A6_ORIGINAL_IPV4", original_ip, flush=True)
        if not original_ip:
            print("A6_IPV4_DRIFT=SKIPPED no pinned ipv4.address", flush=True)
        else:
            drift_ip = drifted_ipv4(original_ip)
            print("A6_DRIFT_IPV4", drift_ip, flush=True)
            subprocess.check_call(
                ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", f"ipv4.address={drift_ip}"]
            )
            snapshot("ip-drift")
            refuse_start(client, box_id, f"pr333-a6d-start-ip-{STAMP}", "A6_START_IP")
            subprocess.check_call(
                ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", f"ipv4.address={original_ip}"]
            )
        snapshot("restored")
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
