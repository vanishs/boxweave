#!/usr/bin/env python3
"""PR #333 A2 default IPv4 isolation on the d1f5cb76 installed lab.

Creates two nested Boxes with no Peer grant, requires local HTTP success,
both directions denied, NIC filtering, scoped ACLs and visible bridge
ports. Pins the d1f5cb76 candidate. Leaves the pair for later A2 IPv6,
guest stop/start and nested Incus-restart checks. Does not print tokens.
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
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5a2i"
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
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def guest(client: LoopbackMCP, box: str, code: str, key: str, *args: str, expected: int = 0) -> dict:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", code, *args], "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")
    return done


def probe_local(client: LoopbackMCP, box: str, key: str) -> bool:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", HTTP, "127.0.0.1"], "timeout_ms": 15000}, key)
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


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def instance_ipv4(name: str) -> str:
    raw = subprocess.check_output(["incus", "list", name, "--project", PROJECT, "-f", "json"], text=True)
    rows = json.loads(raw)
    match = [row for row in rows if row.get("name") == name]
    if len(match) != 1:
        raise SystemExit(f"expected one instance named {name}: {raw}")
    net = ((match[0].get("state") or {}).get("network") or {}).get("eth0") or {}
    for addr in net.get("addresses") or []:
        if addr.get("family") == "inet" and addr.get("scope") == "global":
            ipv4 = addr.get("address") or ""
            if ipv4.count(".") == 3:
                return ipv4
    raise SystemExit(f"missing ipv4 for {name}")


def nic_acl(name: str) -> None:
    raw = subprocess.check_output(
        ["incus", "config", "show", name, "--project", PROJECT, "--expanded"],
        text=True,
    )
    print(f"A2_NIC {name}", flush=True)
    print(raw, flush=True)
    for key in ("security.ipv4_filtering", "security.ipv6_filtering", "security.mac_filtering"):
        if f'{key}: "true"' not in raw and f"{key}: true" not in raw:
            raise SystemExit(f"{name} missing {key}")
    if "security.acls: bw-peer-" not in raw:
        raise SystemExit(f"{name} missing scoped peer ACL")


def ensure_box(client: LoopbackMCP, name: str, key: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        raise SystemExit(f"{name} already exists; refuse recreate")
    created = op(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": False,
            "start": True,
        },
        key,
    )
    created_id = created.get("box_uuid") or created.get("box_id") or box_id(listed_boxes(client)[name])
    if not created_id:
        raise SystemExit(f"create {name} missing box id")
    return created_id


def ensure_http(client: LoopbackMCP, box: str, suffix: str) -> None:
    if probe_local(client, box, f"pr333-a2i-http-probe-{suffix}-{STAMP}"):
        print(f"A2_HTTP_ALREADY {suffix}", flush=True)
        return
    guest(client, box, APP, f"pr333-a2i-http-start-{suffix}-{STAMP}")
    guest(client, box, "import time;time.sleep(1)", f"pr333-a2i-http-wait-{suffix}-{STAMP}")
    guest(client, box, HTTP, f"pr333-a2i-http-local-{suffix}-{STAMP}", "127.0.0.1")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a2_isolation.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        a = ensure_box(client, NAME_A, f"pr333-a2i-create-a-{STAMP}")
        b = ensure_box(client, NAME_B, f"pr333-a2i-create-b-{STAMP}")
        if a == b:
            raise SystemExit("duplicate box uuid")
        for suffix, box in (("a", a), ("b", b)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
                f"pr333-a2i-ready-{suffix}-{STAMP}",
            )
            ensure_http(client, box, suffix)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        nic_acl(NAME_A)
        nic_acl(NAME_B)
        print("A2_BRIDGE_PORTS", flush=True)
        subprocess.run(["bridge", "link"], check=False)
        guest(client, a, HTTP, f"pr333-a2i-deny-a-to-b-{STAMP}", ip_b, expected=7)
        guest(client, b, HTTP, f"pr333-a2i-deny-b-to-a-{STAMP}", ip_a, expected=7)
        guest(client, a, HTTP, f"pr333-a2i-local-recheck-a-{STAMP}", "127.0.0.1")
        guest(client, b, HTTP, f"pr333-a2i-local-recheck-b-{STAMP}", "127.0.0.1")
        print("PR333_A2_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
