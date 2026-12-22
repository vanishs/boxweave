#!/usr/bin/env python3
"""PR #333 A2 default isolation for two nested Boxes.

Requires an installed scoped-lan-v1 controller in a dedicated lab.
Reuses named Boxes from a previous interrupted run when present.
Proves local HTTP responders, then requires peer denial in both
directions on IPv4. Looks up Incus instances by name, never by UUID.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

BIN = "/usr/local/bin/boxweave"
PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a2.receipt")
NAME_A = "pr333-a2-a"
NAME_B = "pr333-a2-b"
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


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a2")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def guest(client: LoopbackMCP, box: str, code: str, key: str, *args: str, expected: int = 0) -> dict:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", code, *args]}, key)
    out = client.operation_output(done["operation_id"])
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")
    return done


def probe_local(client: LoopbackMCP, box: str, key: str) -> bool:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", HTTP, "127.0.0.1"]}, key)
    out = client.operation_output(done["operation_id"])
    return int(out.get("exit_code", -1)) == 0


def instance_ipv4(name: str) -> str:
    raw = subprocess.check_output(
        ["incus", "list", name, "--project", PROJECT, "-f", "json"],
        text=True,
    )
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


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def ensure_box(client: LoopbackMCP, name: str, key: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        print(f"A2_REUSE {name} {existing['box_id']} {existing.get('native_state')}", flush=True)
        return existing["box_id"]
    created = op(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": "local:boxweave-ubuntu-24.04",
            "internet": True,
            "start": True,
        },
        key,
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def ensure_http(client: LoopbackMCP, box: str, suffix: str) -> None:
    if probe_local(client, box, f"pr333-a2-http-probe-{suffix}-20261220c"):
        print(f"A2_HTTP_ALREADY {suffix}", flush=True)
        return
    guest(client, box, APP, f"pr333-a2-http-start-{suffix}-20261220c")
    guest(client, box, "import time;time.sleep(1)", f"pr333-a2-http-wait-{suffix}-20261220c")
    guest(client, box, HTTP, f"pr333-a2-http-local-{suffix}-20261220c", "127.0.0.1")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_isolation.py --exact-installed-lab")
    if not Path(BIN).is_file():
        raise SystemExit("installed controller missing")
    if not RECEIPT.exists():
        raise SystemExit("existing A2 receipt missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        a = ensure_box(client, NAME_A, "pr333-a2-create-a-20261220c")
        b = ensure_box(client, NAME_B, "pr333-a2-create-b-20261220c")
        if a == b:
            raise SystemExit("duplicate box uuid")
        for suffix, box, name in (("a", a, NAME_A), ("b", b, NAME_B)):
            if listed_boxes(client)[name].get("native_state") != "Running":
                op(client, "box_start", {"box_id": box}, f"pr333-a2-start-{suffix}-20261220c")
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
                f"pr333-a2-ready-{suffix}-20261220c",
            )
            ensure_http(client, box, suffix)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        nic_acl(NAME_A)
        nic_acl(NAME_B)
        print("A2_BRIDGE_PORTS", flush=True)
        subprocess.run(["bridge", "link"], check=False)
        guest(client, a, HTTP, "pr333-a2-deny-a-to-b-20261220c", ip_b, expected=7)
        guest(client, b, HTTP, "pr333-a2-deny-b-to-a-20261220c", ip_a, expected=7)
        guest(client, a, HTTP, "pr333-a2-local-recheck-a-20261220c", "127.0.0.1")
        guest(client, b, HTTP, "pr333-a2-local-recheck-b-20261220c", "127.0.0.1")
        print("PR333_A2_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
