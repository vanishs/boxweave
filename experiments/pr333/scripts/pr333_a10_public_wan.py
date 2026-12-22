#!/usr/bin/env python3
"""PR #333 A10 public WAN check on a nested lab with a reviewed public exit.

Requires EXIT_MATCH_ROUTE_ONLY from lan_route_check.py, L1 HTTPS success,
guest on/off/on for the pinned public address, and protected denial.
Does not change NAT, ACLs, or host forwarding. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a10.receipt")
PROJECT = "user-1001"
NAME = "pr333-a10-g1"
HOST = "example.com"
PROTECTED = "10.249.1.1"
STAMP = "20261221w"


def run(argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def curl(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return run(argv, timeout=20)


def guest_ip() -> str:
    out = subprocess.check_output(
        ["incus", "--project", PROJECT, "list", NAME, "--format", "json"],
        text=True,
    )
    rows = json.loads(out)
    if not rows:
        raise SystemExit("guest missing")
    state = rows[0].get("state") or {}
    network = (state.get("network") or {}).get("eth0") or {}
    for addr in network.get("addresses") or []:
        if addr.get("family") == "inet" and addr.get("scope") == "global":
            return addr["address"]
    raise SystemExit("guest IPv4 missing")


def resolve_public() -> str:
    out = subprocess.check_output(["getent", "ahostsv4", HOST], text=True)
    for line in out.splitlines():
        ip = line.split()[0]
        if ip.count(".") == 3:
            return ip
    raise SystemExit("public IPv4 missing")


def l1_https(ip: str) -> subprocess.CompletedProcess[str]:
    return curl(
        [
            "curl",
            "-fsS",
            "--max-time",
            "15",
            "--resolve",
            f"{HOST}:443:{ip}",
            f"https://{HOST}/",
            "-o",
            "/dev/null",
            "-w",
            "L1_HTTP %{http_code}\n",
        ]
    )


def guest_https(ip: str) -> subprocess.CompletedProcess[str]:
    return run(
        [
            "incus",
            "--project",
            PROJECT,
            "exec",
            NAME,
            "--",
            "curl",
            "-fsS",
            "--max-time",
            "15",
            "--resolve",
            f"{HOST}:443:{ip}",
            f"https://{HOST}/",
            "-o",
            "/dev/null",
            "-w",
            "GUEST_HTTP %{http_code}\n",
        ],
        timeout=25,
    )


def guest_protected() -> subprocess.CompletedProcess[str]:
    return run(
        [
            "incus",
            "--project",
            PROJECT,
            "exec",
            NAME,
            "--",
            "curl",
            "-fsS",
            "--max-time",
            "8",
            f"https://{PROTECTED}/",
            "-o",
            "/dev/null",
            "-w",
            "PROT_HTTP %{http_code}\n",
        ],
        timeout=15,
    )


def set_internet(client: LoopbackMCP, enabled: bool, key: str) -> None:
    listed = client.call("box_list", {"name": NAME}).structured
    boxes = listed.get("boxes") or []
    if not boxes:
        raise SystemExit("inner guest missing")
    box_id = boxes[0]["box_id"]
    reply = client.call(
        "box_update",
        {
            "box_id": box_id,
            "internet": enabled,
            "idempotency_key": key,
            "work_ref": "pr333-a10",
        },
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=120)
    print("INTERNET", enabled, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"internet toggle failed {done['operation_id']}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a10_public_wan.py --exact-installed-lab")
    guest = guest_ip()
    public = resolve_public()
    print("GUEST", guest, "PUBLIC", public, "HOST", HOST, flush=True)
    route = run(
        [
            "python3",
            "/root/pr333/src/scripts/lan_route_check.py",
            PROJECT,
            guest,
            public,
        ]
    )
    sys.stdout.write(route.stdout)
    sys.stderr.write(route.stderr)
    print("ROUTE_RC", route.returncode, flush=True)
    if route.returncode != 0 or "EXIT_MATCH_ROUTE_ONLY" not in route.stdout:
        raise SystemExit("EXIT_MISMATCH or route diagnostic failed")
    l1 = l1_https(public)
    print("L1_RC", l1.returncode, (l1.stdout or l1.stderr).strip(), flush=True)
    if l1.returncode != 0:
        raise SystemExit("L1 public HTTPS control failed")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        set_internet(client, True, f"pr333-a10-wan-on1-{STAMP}")
        on1 = guest_https(public)
        print("GUEST_ON1_RC", on1.returncode, (on1.stdout or on1.stderr).strip(), flush=True)
        set_internet(client, False, f"pr333-a10-wan-off-{STAMP}")
        off = guest_https(public)
        print("GUEST_OFF_RC", off.returncode, (off.stdout or off.stderr).strip(), flush=True)
        prot = guest_protected()
        print("GUEST_PROT_RC", prot.returncode, (prot.stdout or prot.stderr).strip(), flush=True)
        l1_off = l1_https(public)
        print("L1_DURING_OFF_RC", l1_off.returncode, (l1_off.stdout or l1_off.stderr).strip(), flush=True)
        set_internet(client, True, f"pr333-a10-wan-on2-{STAMP}")
        on2 = guest_https(public)
        print("GUEST_ON2_RC", on2.returncode, (on2.stdout or on2.stderr).strip(), flush=True)
    if on1.returncode != 0 or on2.returncode != 0:
        raise SystemExit("guest public HTTPS failed while internet on")
    if off.returncode == 0:
        raise SystemExit("guest public HTTPS succeeded while internet off")
    if prot.returncode == 0:
        raise SystemExit("protected destination was reachable")
    if l1_off.returncode != 0:
        raise SystemExit("L1 control failed during guest denial")
    print("PR333_A10_PUBLIC_WAN=PASS", flush=True)


if __name__ == "__main__":
    main()
