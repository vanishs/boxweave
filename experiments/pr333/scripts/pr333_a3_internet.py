#!/usr/bin/env python3
"""PR #333 A3 internet switch, WAN, gateway and protected-prefix checks.

Uses the nested A2 pair. Ordinary LAN HTTPS behind the same exit is recorded
separately because this lab's uplink LAN is the protected outer prefix.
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

PORT = 18091
TAG = "A3PROT"
WAN = r"""
import http.client,ssl,sys
try:
    c=http.client.HTTPSConnection("example.com", timeout=8, context=ssl.create_default_context())
    c.request("GET","/")
    r=c.getresponse(); r.read()
    sys.exit(0 if r.status in (200,301,302) else 8)
except OSError:
    sys.exit(7)
"""
PING = r"""
import subprocess,sys
rc=subprocess.call(["ping","-c","1","-W","2",sys.argv[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
sys.exit(0 if rc==0 else 7)
"""
DNS = r"""
import socket,sys
try:
    socket.getaddrinfo("example.com", 443)
except OSError:
    sys.exit(7)
"""
TCP = rf"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1], {PORT}), 3)
    data=s.recv(16); s.close()
    sys.exit(0 if data==b"{TAG}" else 8)
except OSError:
    sys.exit(7)
"""
SERVER = rf"""
import socket
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", {PORT})); s.listen(16)
while True:
    c,_=s.accept()
    try:
        c.sendall(b"{TAG}")
    finally:
        c.close()
"""


def ipv4_of(dev: str) -> str:
    raw = subprocess.check_output(["ip", "-4", "-br", "addr", "show", dev], text=True)
    for item in raw.split():
        if "/" in item and item[0].isdigit():
            return item.split("/")[0]
    raise SystemExit(f"missing ipv4 on {dev}: {raw}")


def gateway4() -> str:
    raw = subprocess.check_output(["incus", "network", "get", "incusbr-1001", "ipv4.address"], text=True).strip()
    return raw.split("/")[0]


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a3_internet.py --exact-installed-lab")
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
            "pr333-a3-ready-a-20261220b",
        )
        guest(client, a, WAN, "pr333-a3-wan-on-20261220b")
        guest(client, a, DNS, "pr333-a3-dns-on-20261220b")
        guest(client, a, PING, "pr333-a3-gw-on-20261220b", gw)
        guest(client, a, TCP, "pr333-a3-protected-on-20261220b", uplink, expected=7)
        op(client, "box_update", {"box_id": a, "internet": False}, "pr333-a3-internet-off-20261220b")
        guest(client, a, WAN, "pr333-a3-wan-off-20261220b", expected=7)
        guest(client, a, PING, "pr333-a3-gw-off-20261220b", gw, expected=7)
        guest(client, a, TCP, "pr333-a3-protected-off-20261220b", uplink, expected=7)
        op(client, "box_update", {"box_id": a, "internet": True}, "pr333-a3-internet-on-20261220b")
        guest(client, a, WAN, "pr333-a3-wan-reon-20261220b")
        guest(client, a, DNS, "pr333-a3-dns-reon-20261220b")
        guest(client, a, TCP, "pr333-a3-protected-reon-20261220b", uplink, expected=7)
        print("PR333_A3_INTERNET=PASS", flush=True)
        print("PR333_A3_ORDINARY_LAN=OPEN nested uplink LAN is protected outer prefix", flush=True)


if __name__ == "__main__":
    main()
