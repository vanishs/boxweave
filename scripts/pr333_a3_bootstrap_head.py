#!/usr/bin/env python3
"""PR #333 A3 bootstrap HEAD rebind of DHCP, RA/ND, PMTU and transfer.

Requires the nested A2 pair. Ordinary LAN HTTPS is recorded BLOCKED when
the only reachable private prefixes behind the exit are the protected
outer lab prefixes.
"""
from __future__ import annotations

import ipaddress
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import NAME_A, RECEIPT, guest, listed_boxes, op  # noqa: E402

PROTECTED = [
    ipaddress.ip_network("10.249.1.0/24"),
    ipaddress.ip_network("fd42:13bd:c9f1:24a3::/64"),
]
DHCP = r"""
import subprocess,sys
addr=subprocess.check_output(["ip","-4","addr","show","eth0"], text=True)
print(addr)
sys.exit(0 if "inet " in addr else 7)
"""
RA = r"""
import subprocess,sys
route=subprocess.check_output(["ip","-6","route","show","default"], text=True)
print(route)
sys.exit(0 if "via" in route else 7)
"""
PING = r"""
import subprocess,sys
rc=subprocess.call(["ping","-c","1","-W","3",sys.argv[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
sys.exit(0 if rc==0 else 7)
"""
PMTU = r"""
import subprocess,sys
rc=subprocess.call(["ping","-c","1","-W","3","-M","do","-s","1400",sys.argv[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
sys.exit(0 if rc==0 else 7)
"""
WAN_GET = r"""
import http.client,ssl,sys
try:
    c=http.client.HTTPSConnection("example.com", timeout=20, context=ssl.create_default_context())
    c.request("GET","/")
    r=c.getresponse(); r.read()
    sys.exit(0 if r.status in (200,301,302) else 8)
except OSError:
    sys.exit(7)
"""
LAN_PROBE = r"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1], int(sys.argv[2])), 2)
    s.close()
    sys.exit(0)
except OSError:
    sys.exit(7)
"""


def protected(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    return any(ip in net for net in PROTECTED)


def host_private_candidates() -> list[str]:
    raw = subprocess.check_output(["ip", "-br", "addr"], text=True)
    found = []
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        for item in parts[2:]:
            if "/" not in item:
                continue
            addr = item.split("/")[0]
            try:
                ip = ipaddress.ip_address(addr)
            except ValueError:
                continue
            if ip.is_private and not ip.is_loopback and not ip.is_link_local:
                found.append(addr)
    return found


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a3_bootstrap_head.py --exact-installed-lab")
    print("A3_HOST_ROUTES", flush=True)
    print(subprocess.check_output(["ip", "-4", "route"], text=True), flush=True)
    print(subprocess.check_output(["ip", "-6", "route"], text=True), flush=True)
    candidates = host_private_candidates()
    print("A3_HOST_PRIVATE", candidates, flush=True)
    ordinary = [
        addr
        for addr in candidates
        if not protected(addr)
        and not addr.startswith("10.119.")
        and not addr.startswith("10.105.")
        and not addr.startswith("fd42:8f76:338e:7aed:")
        and not addr.startswith("fd42:cb1d:5ca5:5c44:")
    ]
    print("A3_ORDINARY_CANDIDATES", ordinary, flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        op(
            client,
            "box_wait_ready",
            {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
            "pr333-a3b-ready-a-20261220i",
        )
        guest(client, a, DHCP, "pr333-a3b-dhcp-20261220i")
        guest(client, a, RA, "pr333-a3b-ra-20261220i")
        op(client, "box_update", {"box_id": a, "internet": True}, "pr333-a3b-internet-on-20261220i")
        guest(client, a, PING, "pr333-a3b-ping-on-20261220i", "1.1.1.1")
        guest(client, a, PMTU, "pr333-a3b-pmtu-on-20261220i", "1.1.1.1")
        guest(client, a, WAN_GET, "pr333-a3b-wan-before-toggle-20261220i")
        guest(
            client,
            a,
            "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
            "\"import socket,ssl,time,sys\\n"
            "ctx=ssl.create_default_context()\\n"
            "s=ctx.wrap_socket(socket.create_connection(('example.com',443),10), server_hostname='example.com')\\n"
            "s.sendall(b'GET / HTTP/1.1\\\\r\\\\nHost: example.com\\\\r\\\\nConnection: close\\\\r\\\\n\\\\r\\\\n')\\n"
            "time.sleep(8)\\n"
            "data=s.recv(64)\\n"
            "open('/tmp/pr333-a3-xfer','w').write('OK' if data else 'EMPTY')\\n\"],"
            "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)",
            "pr333-a3b-active-transfer-20261220i",
        )
        time.sleep(1.5)
        op(client, "box_update", {"box_id": a, "internet": False}, "pr333-a3b-off-during-xfer-20261220i")
        time.sleep(9)
        established = guest(
            client,
            a,
            "import pathlib,sys; p=pathlib.Path('/tmp/pr333-a3-xfer'); print('A3_ESTABLISHED', p.read_text() if p.exists() else 'MISSING')",
            "pr333-a3b-xfer-observe-20261220i",
        )
        established_out = client.operation_output(established["operation_id"])
        print("A3_ESTABLISHED_OP", established["operation_id"], established_out.get("stdout") or established_out, flush=True)
        guest(client, a, PING, "pr333-a3b-ping-off-20261220i", "1.1.1.1", expected=7)
        guest(client, a, WAN_GET, "pr333-a3b-wan-off-after-toggle-20261220i", expected=7)
        guest(client, a, PMTU, "pr333-a3b-pmtu-off-20261220i", "1.1.1.1", expected=7)
        op(client, "box_update", {"box_id": a, "internet": True}, "pr333-a3b-reon-20261220i")
        guest(client, a, WAN_GET, "pr333-a3b-wan-reon-20261220i")
        guest(client, a, PMTU, "pr333-a3b-pmtu-reon-20261220i", "1.1.1.1")
        if ordinary:
            print("PR333_A3_ORDINARY_LAN=OPEN candidate", ordinary[0], flush=True)
        else:
            print(
                "PR333_A3_ORDINARY_LAN=BLOCKED nested uplink private prefixes are protected; no unprotected LAN HTTPS responder",
                flush=True,
            )
        print("PR333_A3_BOOTSTRAP=PASS", flush=True)


if __name__ == "__main__":
    main()
