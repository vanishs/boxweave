#!/usr/bin/env python3
"""PR #333 A3 internet switch after A2 Box reuse.

Same probes as pr333_a3_internet.py with fresh idempotency keys.
Ordinary LAN HTTPS remains OPEN because this lab uplink is the protected
outer prefix.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    NAME_A,
    RECEIPT,
    guest,
    listed_boxes,
    op,
)
from pr333_a3_internet import DNS, PING, PORT, SERVER, TAG, TCP, WAN, gateway4, ipv4_of  # noqa: E402


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a3_internet_r2.py --exact-installed-lab")
    subprocess.Popen(
        [sys.executable, "-c", SERVER],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    time.sleep(0.4)
    uplink = ipv4_of("eth0")
    gw = gateway4()
    local = socket.create_connection((uplink, PORT), 3)
    data = local.recv(16)
    local.close()
    if data != TAG.encode():
        raise SystemExit("protected responder failed on host uplink")
    print(f"A3_PROTECTED_RESPONDER {uplink}:{PORT} gw={gw}", flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        op(
            client,
            "box_wait_ready",
            {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
            "pr333-a3-ready-a-20261220r2",
        )
        guest(client, a, WAN, "pr333-a3-wan-on-20261220r2")
        guest(client, a, DNS, "pr333-a3-dns-on-20261220r2")
        guest(client, a, PING, "pr333-a3-gw-on-20261220r2", gw)
        guest(client, a, TCP, "pr333-a3-protected-on-20261220r2", uplink, expected=7)
        op(client, "box_update", {"box_id": a, "internet": False}, "pr333-a3-internet-off-20261220r2")
        guest(client, a, WAN, "pr333-a3-wan-off-20261220r2", expected=7)
        guest(client, a, PING, "pr333-a3-gw-off-20261220r2", gw, expected=7)
        guest(client, a, TCP, "pr333-a3-protected-off-20261220r2", uplink, expected=7)
        op(client, "box_update", {"box_id": a, "internet": True}, "pr333-a3-internet-on-20261220r2")
        guest(client, a, WAN, "pr333-a3-wan-reon-20261220r2")
        guest(client, a, DNS, "pr333-a3-dns-reon-20261220r2")
        guest(client, a, TCP, "pr333-a3-protected-reon-20261220r2", uplink, expected=7)
        print("PR333_A3_INTERNET=PASS", flush=True)
        print("PR333_A3_ORDINARY_LAN=OPEN nested uplink LAN is protected outer prefix", flush=True)


if __name__ == "__main__":
    main()
