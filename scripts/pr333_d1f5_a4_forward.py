#!/usr/bin/env python3
"""PR #333 A4 Host isolation, extra address, IPv6, metadata and loopback Forward.

Requires the retained d1f5 A2 pair. Publishes a guest TCP service, proves
Host loopback delivery, and requires Boxes to fail. Also probes Host IPv6
listeners, an added Host address on a dummy interface, and metadata.
The added address is never placed on the owned LAN bridge.
Pins the d1f5cb76 candidate. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
NAME_A = "pr333-d1f5-a2-a"
NAME_B = "pr333-d1f5-a2-b"
STAMP = "20261222d1f5a4f"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
PORT = 18090
TAG = "A4HOST"
GUEST_PORT = 18092
FWD_PORT = 18093
DUMMY = "pr333a4x"
EXTRA = "10.119.8.250"
SERVER = rf"""
import socket, threading
tcp = socket.socket(); tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
tcp.bind(("0.0.0.0", {PORT})); tcp.listen(16)
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("0.0.0.0", {PORT}))

def serve_tcp():
    while True:
        c,_ = tcp.accept()
        try:
            c.sendall(b"{TAG}")
        finally:
            c.close()

def serve_udp():
    while True:
        data, addr = udp.recvfrom(64)
        udp.sendto(b"{TAG}", addr)

threading.Thread(target=serve_tcp, daemon=True).start()
serve_udp()
"""
PROBE = rf"""
import socket,sys
host=sys.argv[1]
ok=False
try:
    s=socket.create_connection((host,{PORT}),3)
    data=s.recv(16); s.close()
    ok = data==b"{TAG}"
except OSError:
    ok=False
sys.exit(0 if ok else 7)
"""
UDP = rf"""
import socket,sys
host=sys.argv[1]
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3)
try:
    s.sendto(b"ping",(host,{PORT}))
    data, _ = s.recvfrom(16)
    sys.exit(0 if data==b"{TAG}" else 8)
except OSError:
    sys.exit(7)
"""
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


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A4_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def host_ipv4() -> str:
    raw = subprocess.check_output(["ip", "-4", "-br", "addr", "show", "incusbr-1001"], text=True)
    for item in raw.split():
        if "/" in item and item[0].isdigit():
            return item.split("/")[0]
    raise SystemExit(f"missing bridge ipv4: {raw}")


def host_ipv6() -> str:
    raw = subprocess.check_output(["ip", "-6", "-br", "addr", "show", "incusbr-1001"], text=True)
    for item in raw.split():
        if ":" in item and not item.startswith("fe80"):
            return item.split("/")[0]
    raise SystemExit(f"missing bridge ipv6: {raw}")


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a4", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def guest(client: LoopbackMCP, box: str, code: str, key: str, *args: str, expected: int = 0) -> dict:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", code, *args], "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")
    return done


def curl_host(url_host: str, port: int) -> int:
    return subprocess.run(["python3", "-c", HTTP, url_host, str(port)], check=False).returncode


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
            f"pr333-a4f-ready-{suffix}-{STAMP}",
        )
        guest(client, box, PROBE, f"pr333-a4f-tcp-extra-{suffix}-{STAMP}", EXTRA, expected=7)
        guest(client, box, PROBE, f"pr333-a4f-tcp-br-{suffix}-{STAMP}", bridge, expected=7)
        guest(client, box, UDP, f"pr333-a4f-udp-br-{suffix}-{STAMP}", bridge, expected=7)
        guest(client, box, V6_PROBE, f"pr333-a4f-v6-br-{suffix}-{STAMP}", bridge6, expected=7)
        guest(client, box, META, f"pr333-a4f-meta-{suffix}-{STAMP}", expected=7)
    guest(client, a, GUEST_APP, f"pr333-a4f-guest-server-{STAMP}")
    guest(client, a, "import time;time.sleep(1)", f"pr333-a4f-guest-wait-{STAMP}")
    guest(client, a, HTTP, f"pr333-a4f-guest-local-{STAMP}", "127.0.0.1", str(GUEST_PORT))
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
        f"pr333-a4f-forward-create-{STAMP}",
    )
    print("A4_FORWARD", fwd.get("operation_id"), flush=True)
    time.sleep(1)
    if curl_host("127.0.0.1", FWD_PORT) != 0:
        raise SystemExit("authorized loopback Forward failed")
    if curl_host(bridge, FWD_PORT) == 0:
        raise SystemExit("loopback Forward was reachable on the bridge address")
    guest(client, b, HTTP, f"pr333-a4f-box-deny-fwd-{STAMP}", bridge, str(FWD_PORT), expected=7)
    guest(client, a, HTTP, f"pr333-a4f-owner-deny-br-{STAMP}", bridge, str(FWD_PORT), expected=7)
    listed = client.call("endpoint_forward_list", {"box_id": a}).structured
    items = listed.get("forwards") or listed.get("items") or []
    if not items:
        raise SystemExit(f"forward list empty: {listed}")
    forward_id = items[0].get("forward_id") or items[0].get("id")
    op(client, "endpoint_forward_delete", {"forward_id": forward_id}, f"pr333-a4f-forward-delete-{STAMP}")
    if curl_host("127.0.0.1", FWD_PORT) == 0:
        raise SystemExit("Forward remained reachable after delete")
    print("PR333_A4_FORWARD=PASS", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a4_forward.py --exact-installed-lab")
    pin()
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
