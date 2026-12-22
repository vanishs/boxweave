#!/usr/bin/env python3
"""PR #333 A2 IPv6 default isolation r2 on the d1f5cb76 installed lab.

The first helper used a single 256-byte recv and treated a headers-only
chunk as a body mismatch. This retry reads until the A2V6 body or EOF.
Uses the retained A2 pair. Pins the d1f5cb76 candidate. Does not print tokens.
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
STAMP = "20261222d1f5a2v6r2"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
SERVER = r"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import socket
class S(HTTPServer):
    address_family = socket.AF_INET6
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"A2V6")
    def log_message(self, *_args):
        return
S(("::", 18081), H).serve_forever()
"""
APP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HTTP = r"""
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1],18081,timeout=3)
    c.request("GET","/")
    r=c.getresponse()
    body=r.read()
    if r.status!=200 or body!=b"A2V6":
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


def guest(client: LoopbackMCP, box: str, code: str, key: str, *args: str, expected: int = 0) -> dict:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", code, *args], "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")
    return done


def probe_local(client: LoopbackMCP, box: str, key: str) -> bool:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", HTTP, "::1"], "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    return int(out.get("exit_code", -1)) == 0


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or page.get("items") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def instance_ipv6(name: str) -> str:
    raw = subprocess.check_output(["incus", "list", name, "--project", PROJECT, "-f", "json"], text=True)
    rows = json.loads(raw)
    match = [row for row in rows if row.get("name") == name]
    if len(match) != 1:
        raise SystemExit(f"expected one instance named {name}: {raw}")
    net = ((match[0].get("state") or {}).get("network") or {}).get("eth0") or {}
    for addr in net.get("addresses") or []:
        if addr.get("family") == "inet6" and addr.get("scope") == "global":
            ipv6 = addr.get("address") or ""
            if ":" in ipv6:
                return ipv6
    raise SystemExit(f"missing ipv6 for {name}")


def ensure_http(client: LoopbackMCP, box: str, suffix: str) -> None:
    if probe_local(client, box, f"pr333-a2v6-probe-{suffix}-{STAMP}"):
        print(f"A2_V6_HTTP_ALREADY {suffix}", flush=True)
        return
    guest(client, box, APP, f"pr333-a2v6-start-{suffix}-{STAMP}")
    guest(client, box, "import time;time.sleep(1)", f"pr333-a2v6-wait-{suffix}-{STAMP}")
    guest(client, box, HTTP, f"pr333-a2v6-local-{suffix}-{STAMP}", "::1")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a2_ipv6_r2.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if NAME_A not in boxes or NAME_B not in boxes:
            raise SystemExit("A2 pair missing")
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        for suffix, box, name in (("a", a, NAME_A), ("b", b, NAME_B)):
            if (boxes[name].get("native_state") or boxes[name].get("status")) != "Running":
                op(client, "box_start", {"box_id": box}, f"pr333-a2v6-startbox-{suffix}-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
                f"pr333-a2v6-ready-{suffix}-{STAMP}",
            )
            ensure_http(client, box, suffix)
        ip_a, ip_b = instance_ipv6(NAME_A), instance_ipv6(NAME_B)
        print(f"A2_V6_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        guest(client, a, HTTP, f"pr333-a2v6-deny-a-to-b-{STAMP}", ip_b, expected=7)
        guest(client, b, HTTP, f"pr333-a2v6-deny-b-to-a-{STAMP}", ip_a, expected=7)
        guest(client, a, HTTP, f"pr333-a2v6-local-recheck-a-{STAMP}", "::1")
        guest(client, b, HTTP, f"pr333-a2v6-local-recheck-b-{STAMP}", "::1")
        print("PR333_A2_IPV6_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
