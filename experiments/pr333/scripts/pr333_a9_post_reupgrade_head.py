#!/usr/bin/env python3
"""PR #333 populated post-reupgrade packet checks after v1.7.1 round trip.

Starts retained Boxes, proves local HTTP, requires isolation between
ungranted pairs, then grants one direction and checks allow plus reverse deny.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
PROJECT = "user-1001"
STAMP = "20261220u3"
SRC = "pr333-a9m-peer-src"
DST = "pr333-a9m-peer-dst"
OTHER = "pr333-a9m-control"
HTTP_SERVER = r"""
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"A9OK")
    def log_message(self, *_args):
        return
HTTPServer(("0.0.0.0", 18080), H).serve_forever()
"""
APP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(HTTP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
PROBE = r"""
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1],18080,timeout=3)
    c.request("GET","/"); r=c.getresponse(); body=r.read()
    sys.exit(0 if r.status==200 and body==b"A9OK" else 8)
except OSError:
    sys.exit(7)
"""


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9u3")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def guest(client: LoopbackMCP, box_id: str, code: str, key: str, *args: str, expected: int = 0) -> None:
    done = succeed(
        client,
        "box_exec",
        {"box_id": box_id, "argv": ["python3", "-c", code, *args], "timeout_ms": 15000},
        key,
    )
    out = client.operation_output(done["operation_id"])
    code_out = int(out.get("exit_code", -1))
    print("guest", done["operation_id"], "exit", code_out, flush=True)
    if code_out != expected:
        raise SystemExit(f"guest {key} exit {code_out} expected {expected}")


def ipv4(name: str) -> str:
    raw = subprocess.check_output(
        ["incus", "list", name, "--project", PROJECT, "--format", "json"],
        text=True,
    )
    rows = json.loads(raw)
    match = [row for row in rows if row.get("name") == name]
    if len(match) != 1:
        raise SystemExit(f"missing instance {name}: {raw}")
    network = ((match[0].get("state") or {}).get("network") or {})
    for nic in network.values():
        for addr in nic.get("addresses") or []:
            if addr.get("family") == "inet" and addr.get("scope") == "global":
                return str(addr.get("address"))
    raise SystemExit(f"missing ipv4 {name}: {network}")


def ensure_http(client: LoopbackMCP, box_id: str, suffix: str) -> None:
    try:
        guest(client, box_id, PROBE, f"pr333-a9u3-http-probe-{suffix}-{STAMP}", "127.0.0.1")
        print(f"A9U_HTTP_ALREADY {suffix}", flush=True)
        return
    except SystemExit:
        pass
    guest(client, box_id, APP, f"pr333-a9u3-http-start-{suffix}-{STAMP}")
    time.sleep(1)
    guest(client, box_id, PROBE, f"pr333-a9u3-http-local-{suffix}-{STAMP}", "127.0.0.1")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_post_reupgrade_head.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9U_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("lan_protocol") != "scoped-lan-v1" or info.get("commit") != "e373e5bae5b3bcefd1b097fd4f8e61855453de5f":
        raise SystemExit("post-upgrade packets require HEAD scoped-lan-v1 e373e5ba")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        boxes = listed_boxes(client)
        for name in (SRC, DST, OTHER):
            if name not in boxes:
                raise SystemExit(f"missing retained Box {name}")
            box_id = boxes[name]["box_id"]
            print("A9U_BOX", name, box_id, boxes[name].get("native_state"), flush=True)
            if boxes[name].get("native_state") != "Running":
                succeed(client, "box_start", {"box_id": box_id}, f"pr333-a9u3-start-{name}-{STAMP}")
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9u3-ready-{name}-{STAMP}",
            )
            ensure_http(client, box_id, name)
        ip_src, ip_dst, ip_other = ipv4(SRC), ipv4(DST), ipv4(OTHER)
        print(f"A9U_ADDR src={ip_src} dst={ip_dst} other={ip_other}", flush=True)
        guest(client, boxes[SRC]["box_id"], PROBE, f"pr333-a9u3-deny-src-dst-{STAMP}", ip_dst, expected=7)
        guest(client, boxes[DST]["box_id"], PROBE, f"pr333-a9u3-deny-dst-src-{STAMP}", ip_src, expected=7)
        guest(client, boxes[SRC]["box_id"], PROBE, f"pr333-a9u3-deny-src-other-{STAMP}", ip_other, expected=7)
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": boxes[SRC]["box_id"], "target_box_id": boxes[DST]["box_id"], "allow": True},
            f"pr333-a9u3-grant-{STAMP}",
        )
        guest(client, boxes[SRC]["box_id"], PROBE, f"pr333-a9u3-allow-src-dst-{STAMP}", ip_dst)
        guest(client, boxes[DST]["box_id"], PROBE, f"pr333-a9u3-deny-reverse-{STAMP}", ip_src, expected=7)
        guest(client, boxes[SRC]["box_id"], PROBE, f"pr333-a9u3-deny-src-other-after-{STAMP}", ip_other, expected=7)
        print("PR333_A9_POST_UPGRADE_PACKETS=PASS", flush=True)


if __name__ == "__main__":
    main()
