#!/usr/bin/env python3
"""PR #333 A4 hairpin, alternate-exit and permitted-client Forward on d1f5cb76.

Requires the retained d1f5 A2 pair. Publishes a guest TCP service on the
nested lab uplink address, proves a permitted Host-side client, and requires
both Boxes to fail hairpin access. Alternate default exits, if present, stay
denied. Pins the d1f5cb76 candidate. Does not print tokens.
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
STAMP = "20261222d1f5a4hpn"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
GUEST_PORT = 18095
FWD_PORT = 18096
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


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A4_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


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


def curl_host(host: str, port: int) -> int:
    return subprocess.run([sys.executable, "-c", HTTP, host, str(port)], check=False).returncode


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a4_hairpin.py --exact-installed-lab")
    pin()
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
        print(f"A4_BOXES a={a} b={b}", flush=True)
        for suffix, box in (("a", a), ("b", b)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a4hpn-ready-{suffix}-{STAMP}",
            )
        guest(client, a, GUEST_APP, f"pr333-a4hpn-guest-server-{STAMP}")
        guest(client, a, "import time;time.sleep(1)", f"pr333-a4hpn-guest-wait-{STAMP}")
        guest(client, a, HTTP, f"pr333-a4hpn-guest-local-{STAMP}", "127.0.0.1", str(GUEST_PORT))
        fwd = op(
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
            f"pr333-a4hpn-forward-create-{STAMP}",
        )
        print("A4_FORWARD", fwd.get("operation_id"), flush=True)
        time.sleep(1)
        if curl_host(uplink, FWD_PORT) != 0:
            raise SystemExit("permitted uplink Forward client failed")
        guest(client, b, HTTP, f"pr333-a4hpn-peer-hairpin-{STAMP}", uplink, str(FWD_PORT), expected=7)
        guest(client, a, HTTP, f"pr333-a4hpn-owner-hairpin-{STAMP}", uplink, str(FWD_PORT), expected=7)
        if extra_exits:
            print("PR333_A4_ALTERNATE_EXIT=OPEN", extra_exits, flush=True)
            raise SystemExit("alternate default exits present")
        print("PR333_A4_ALTERNATE_EXIT=PASS single reviewed exit eth0", flush=True)
        listed = client.call("endpoint_forward_list", {"box_id": a}).structured
        items = listed.get("forwards") or listed.get("items") or []
        if not items:
            raise SystemExit(f"forward list empty: {listed}")
        forward_id = items[0].get("forward_id") or items[0].get("id")
        op(client, "endpoint_forward_delete", {"forward_id": forward_id}, f"pr333-a4hpn-forward-delete-{STAMP}")
        if curl_host(uplink, FWD_PORT) == 0:
            raise SystemExit("Forward remained reachable after delete")
        print("PR333_A4_HAIRPIN=PASS", flush=True)


if __name__ == "__main__":
    main()
