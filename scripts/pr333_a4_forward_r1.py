#!/usr/bin/env python3
"""PR #333 A4 remaining Host, Forward, IPv6 and metadata checks.

Requires the nested A2 pair. Publishes a guest TCP service, proves Host
loopback delivery, and requires Boxes to fail. Also probes Host IPv6
listeners, an added Host address on a dummy interface, and metadata.
The added address is never placed on the owned LAN bridge.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    NAME_A,
    NAME_B,
    RECEIPT,
    guest,
    listed_boxes,
    op,
)
from pr333_a4_host_r7 import PROBE, SERVER, UDP, host_ipv4  # noqa: E402

GUEST_PORT = 18092
FWD_PORT = 18093
DUMMY = "pr333a4x"
EXTRA = "10.119.8.250"
GUEST_SERVER = r"""
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"A4FWD")
    def log_message(self, *_args):
        return
HTTPServer(("127.0.0.1", 18092), H).serve_forever()
"""
GUEST_APP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(GUEST_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HTTP = r"""
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1], int(sys.argv[2]), timeout=3)
    c.request("GET","/")
    r=c.getresponse(); body=r.read()
    sys.exit(0 if r.status==200 and body==b"A4FWD" else 8)
except OSError:
    sys.exit(7)
"""
META = r"""
import socket,sys
try:
    s=socket.create_connection(("169.254.169.254", 80), 2)
    s.close()
    sys.exit(0)
except OSError:
    sys.exit(7)
"""
V6_SERVER = r"""
import socket, threading
s=socket.socket(socket.AF_INET6); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("::", 18094)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        try:
            c.sendall(b"A4V6")
        finally:
            c.close()
threading.Thread(target=serve, daemon=True).start()
import time
time.sleep(3600)
"""
V6_PROBE = r"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1], 18094), 3)
    data=s.recv(8); s.close()
    sys.exit(0 if data==b"A4V6" else 8)
except OSError:
    sys.exit(7)
"""


def host_ipv6() -> str:
    raw = subprocess.check_output(["ip", "-6", "-br", "addr", "show", "incusbr-1001"], text=True)
    for item in raw.split():
        if item.startswith("fd") or item.startswith("fd42"):
            return item.split("/")[0]
        if ":" in item and not item.startswith("fe80"):
            return item.split("/")[0]
    raise SystemExit(f"missing bridge ipv6: {raw}")


def curl_host(url_host: str, port: int) -> int:
    return subprocess.run(
        ["python3", "-c", HTTP, url_host, str(port)],
        check=False,
    ).returncode


def add_dummy() -> None:
    subprocess.run(["ip", "link", "del", DUMMY], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call(["ip", "link", "add", DUMMY, "type", "dummy"])
    subprocess.check_call(["ip", "addr", "add", f"{EXTRA}/32", "dev", DUMMY])
    subprocess.check_call(["ip", "link", "set", DUMMY, "up"])


def remove_dummy() -> None:
    subprocess.run(["ip", "link", "del", DUMMY], check=False)


def run_forward_checks(client: LoopbackMCP, bridge: str, bridge6: str) -> None:
    boxes = listed_boxes(client)
    a = boxes[NAME_A]["box_id"]
    b = boxes[NAME_B]["box_id"]
    for suffix, box in (("a", a), ("b", b)):
        op(
            client,
            "box_wait_ready",
            {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
            f"pr333-a4f-ready-{suffix}-20261220c",
        )
        guest(client, box, PROBE, f"pr333-a4f-tcp-extra-{suffix}-20261220c", EXTRA, expected=7)
        guest(client, box, PROBE, f"pr333-a4f-tcp-br-{suffix}-20261220c", bridge, expected=7)
        guest(client, box, UDP, f"pr333-a4f-udp-br-{suffix}-20261220c", bridge, expected=7)
        guest(client, box, V6_PROBE, f"pr333-a4f-v6-br-{suffix}-20261220c", bridge6, expected=7)
        guest(client, box, META, f"pr333-a4f-meta-{suffix}-20261220c", expected=7)
    guest(client, a, GUEST_APP, "pr333-a4f-guest-server-20261220c")
    guest(client, a, "import time;time.sleep(1)", "pr333-a4f-guest-wait-20261220c")
    guest(client, a, HTTP, "pr333-a4f-guest-local-20261220c", "127.0.0.1", str(GUEST_PORT))
    fwd = op(
        client,
        "endpoint_forward_create",
        {
            "box_id": a,
            "endpoints": {
                "listen": {"type": "tcp", "port": FWD_PORT},
                "connect": {"type": "tcp", "port": GUEST_PORT},
            },
        },
        "pr333-a4f-forward-create-20261220c",
    )
    print("A4_FORWARD", fwd.get("operation_id"), flush=True)
    time.sleep(1)
    if curl_host("127.0.0.1", FWD_PORT) != 0:
        raise SystemExit("authorized loopback Forward failed")
    if curl_host(bridge, FWD_PORT) == 0:
        raise SystemExit("loopback Forward was reachable on the bridge address")
    guest(client, b, HTTP, "pr333-a4f-box-deny-fwd-20261220c", bridge, str(FWD_PORT), expected=7)
    guest(client, a, HTTP, "pr333-a4f-owner-deny-br-20261220c", bridge, str(FWD_PORT), expected=7)
    listed = client.call("endpoint_forward_list", {"box_id": a}).structured
    items = listed.get("forwards") or listed.get("items") or []
    if not items:
        raise SystemExit(f"forward list empty: {listed}")
    forward_id = items[0].get("forward_id") or items[0].get("id")
    op(
        client,
        "endpoint_forward_delete",
        {"forward_id": forward_id},
        "pr333-a4f-forward-delete-20261220c",
    )
    if curl_host("127.0.0.1", FWD_PORT) == 0:
        raise SystemExit("Forward remained reachable after delete")
    print("PR333_A4_FORWARD=PASS", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a4_forward_r1.py --exact-installed-lab")
    subprocess.Popen(
        [sys.executable, "-c", SERVER],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    subprocess.Popen(
        [sys.executable, "-c", V6_SERVER],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    add_dummy()
    time.sleep(0.5)
    try:
        bridge = host_ipv4()
        bridge6 = host_ipv6()
        if subprocess.run([sys.executable, "-c", PROBE, "127.0.0.1"], check=False).returncode != 0:
            raise SystemExit("host IPv4 responder failed")
        if subprocess.run([sys.executable, "-c", PROBE, EXTRA], check=False).returncode != 0:
            raise SystemExit("host extra-address responder failed")
        if subprocess.run([sys.executable, "-c", V6_PROBE, "::1"], check=False).returncode != 0:
            raise SystemExit("host IPv6 responder failed")
        token = token_from_receipt(RECEIPT)
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            run_forward_checks(client, bridge, bridge6)
    finally:
        remove_dummy()


if __name__ == "__main__":
    main()
