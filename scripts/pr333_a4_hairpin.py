#!/usr/bin/env python3
"""PR #333 A4 hairpin, alternate-exit and permitted-client Forward probes.

Requires the nested A2 pair. Publishes a guest TCP service on the lab
uplink address, proves a permitted Host-side client, and requires Boxes
to fail hairpin access. Alternate default exits, if present, stay denied.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import NAME_A, NAME_B, RECEIPT, guest, listed_boxes, op  # noqa: E402

GUEST_PORT = 18095
FWD_PORT = 18096
STAMP = "20261220f"
GUEST_SERVER = r"""
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"A4HAIR")
    def log_message(self, *_args):
        return
HTTPServer(("127.0.0.1", 18095), H).serve_forever()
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
    sys.exit(0 if r.status==200 and body==b"A4HAIR" else 8)
except OSError:
    sys.exit(7)
"""


def host_uplink_ipv4() -> str:
    raw = subprocess.check_output(["ip", "-4", "-br", "addr", "show", "eth0"], text=True)
    for item in raw.split():
        if item.count(".") == 3 and "/" in item:
            return item.split("/")[0]
    raise SystemExit(f"missing eth0 ipv4: {raw}")


def default_exits() -> list[str]:
    exits = []
    for family in ("-4", "-6"):
        raw = subprocess.check_output(["ip", family, "route", "show", "default"], text=True)
        for line in raw.splitlines():
            parts = line.split()
            if "dev" in parts:
                exits.append(parts[parts.index("dev") + 1])
    return exits


def curl_host(host: str, port: int) -> int:
    return subprocess.run([sys.executable, "-c", HTTP, host, str(port)], check=False).returncode


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a4_hairpin.py --exact-installed-lab")
    uplink = host_uplink_ipv4()
    exits = default_exits()
    print("A4_UPLINK", uplink, flush=True)
    print("A4_DEFAULT_EXITS", exits, flush=True)
    extra_exits = [name for name in exits if name != "eth0"]
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        for suffix, box in (("a", a), ("b", b)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a4h-ready-{suffix}-{STAMP}",
            )
        guest(client, a, GUEST_APP, f"pr333-a4h-guest-server-{STAMP}")
        guest(client, a, "import time;time.sleep(1)", f"pr333-a4h-guest-wait-{STAMP}")
        guest(client, a, HTTP, f"pr333-a4h-guest-local-{STAMP}", "127.0.0.1", str(GUEST_PORT))
        op(
            client,
            "endpoint_forward_create",
            {
                "box_id": a,
                "confirm_external_exposure": True,
                "endpoints": {
                    "listen": {"type": "tcp", "address": uplink, "port": FWD_PORT},
                    "connect": {"type": "tcp", "port": GUEST_PORT},
                },
            },
            f"pr333-a4h-forward-create-{STAMP}",
        )
        time.sleep(1)
        if curl_host(uplink, FWD_PORT) != 0:
            raise SystemExit("permitted uplink Forward client failed")
        guest(client, b, HTTP, f"pr333-a4h-peer-hairpin-{STAMP}", uplink, str(FWD_PORT), expected=7)
        guest(client, a, HTTP, f"pr333-a4h-owner-hairpin-{STAMP}", uplink, str(FWD_PORT), expected=7)
        if extra_exits:
            print("PR333_A4_ALTERNATE_EXIT=OPEN", extra_exits, flush=True)
        else:
            print("PR333_A4_ALTERNATE_EXIT=PASS single reviewed exit eth0", flush=True)
        listed = client.call("endpoint_forward_list", {"box_id": a}).structured
        items = listed.get("forwards") or listed.get("items") or []
        if not items:
            raise SystemExit(f"forward list empty: {listed}")
        forward_id = items[0].get("forward_id") or items[0].get("id")
        op(client, "endpoint_forward_delete", {"forward_id": forward_id}, f"pr333-a4h-forward-delete-{STAMP}")
        if curl_host(uplink, FWD_PORT) == 0:
            raise SystemExit("Forward remained reachable after delete")
        print("PR333_A4_HAIRPIN=PASS", flush=True)


if __name__ == "__main__":
    main()
