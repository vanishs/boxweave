#!/usr/bin/env python3
"""A2 guest stop/start isolation on the d1f5cb76 A2 pair.

Stops and starts pr333-d1f5-a2-b, then requires local HTTP and peer denial.
Does not reboot the nested lab Box. Pins the d1f5cb76 candidate.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
PROJECT = "user-1001"
NAME_A = "pr333-d1f5-a2-a"
NAME_B = "pr333-d1f5-a2-b"
STAMP = "20261222d1f5a2b"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
SERVER = r"""
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"A2OK")
    def log_message(self, *_args):
        return
HTTPServer(("0.0.0.0", 18080), H).serve_forever()
"""
APP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HTTP = r"""
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1],18080,timeout=3)
    c.request("GET","/")
    r=c.getresponse()
    body=r.read()
    if r.status!=200 or body!=b"A2OK":
        sys.exit(8)
except OSError:
    sys.exit(7)
"""


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A2_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a2", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def guest(client: LoopbackMCP, box: str, argv: list, key: str) -> int:
    done = op(client, "box_exec", {"box_id": box, "argv": argv, "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    rc = out.get("exit_code")
    return int(rc if rc is not None else 1)


def listed(client: LoopbackMCP) -> dict:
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


def ipv4(name: str) -> str:
    raw = subprocess.check_output(
        ["incus", "--project", PROJECT, "list", name, "--format", "csv", "-c", "4"],
        text=True,
    )
    return raw.split()[0]


def isolate(client: LoopbackMCP, a: str, b: str) -> None:
    op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a2b-ready-a-{STAMP}")
    op(client, "box_wait_ready", {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a2b-ready-b-{STAMP}")
    guest(client, a, ["python3", "-c", APP], f"pr333-a2b-http-a-{STAMP}")
    guest(client, b, ["python3", "-c", APP], f"pr333-a2b-http-b-{STAMP}")
    guest(client, a, ["python3", "-c", "import time;time.sleep(1)"], f"pr333-a2b-wait-a-{STAMP}")
    guest(client, b, ["python3", "-c", "import time;time.sleep(1)"], f"pr333-a2b-wait-b-{STAMP}")
    ip_a, ip_b = ipv4(NAME_A), ipv4(NAME_B)
    print("A2B_IP", ip_a, ip_b, flush=True)
    if guest(client, a, ["python3", "-c", HTTP, "127.0.0.1"], f"pr333-a2b-local-a-{STAMP}") != 0:
        raise SystemExit("local HTTP A failed")
    if guest(client, b, ["python3", "-c", HTTP, "127.0.0.1"], f"pr333-a2b-local-b-{STAMP}") != 0:
        raise SystemExit("local HTTP B failed")
    rc_ab = guest(client, a, ["python3", "-c", HTTP, ip_b], f"pr333-a2b-peer-ab-{STAMP}")
    rc_ba = guest(client, b, ["python3", "-c", HTTP, ip_a], f"pr333-a2b-peer-ba-{STAMP}")
    print("A2B_PEER", rc_ab, rc_ba, flush=True)
    if rc_ab == 0 or rc_ba == 0:
        raise SystemExit("peer traffic unexpectedly succeeded")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a2_guest_reboot.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("A2B_A", a, "A2B_B", b, flush=True)
        op(client, "box_stop", {"box_id": b, "timeout_seconds": 60}, f"pr333-a2b-stop-{STAMP}")
        op(client, "box_start", {"box_id": b}, f"pr333-a2b-start-{STAMP}")
        isolate(client, a, b)
        print("PR333_A2_GUEST_REBOOT=PASS", flush=True)


if __name__ == "__main__":
    main()
