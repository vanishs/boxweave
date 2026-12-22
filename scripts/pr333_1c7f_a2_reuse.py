#!/usr/bin/env python3
"""A2 name reuse on the 1c7f3774 interactive lab.

Creates a dedicated pair, proves isolation, deletes one Box, recreates
the same name, and requires a new UUID with peer denial still in force.
Does not touch the retained A7 isolation pair.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a2.receipt"
PROJECT = "user-1001"
NAME_A = "pr333-a2r-a"
NAME_B = "pr333-a2r-b"
IMAGE = "local:boxweave-ubuntu-24.04"
STAMP = "20261221c7fr"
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
import sys,urllib.request
try:
    urllib.request.urlopen("http://%s:18080/" % sys.argv[1], timeout=3).read()
except OSError:
    sys.exit(7)
"""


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


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a2")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def guest(client: LoopbackMCP, box: str, argv: list, key: str) -> int:
    done = op(client, "box_exec", {"box_id": box, "argv": argv, "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    rc = out.get("exit_code")
    return int(rc if rc is not None else 1)


def ipv4(name: str) -> str:
    raw = subprocess.check_output(
        ["incus", "--project", PROJECT, "list", name, "--format", "csv", "-c", "4"],
        text=True,
    )
    return raw.split()[0]


def ensure(client: LoopbackMCP, name: str, suffix: str) -> str:
    existing = listed(client).get(name)
    if existing:
        print("A2R_EXISTING", name, existing["box_id"], flush=True)
        return existing["box_id"]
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
        f"pr333-a2r-create-{suffix}-{STAMP}",
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        boxes = listed(client)
        box_id = boxes[name]["box_id"]
    print("A2R_CREATED", name, box_id, flush=True)
    return box_id


def isolate(client: LoopbackMCP, a: str, b: str, tag: str) -> None:
    op(
        client,
        "box_wait_ready",
        {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a2r-ready-a-{tag}-{STAMP}",
    )
    op(
        client,
        "box_wait_ready",
        {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a2r-ready-b-{tag}-{STAMP}",
    )
    guest(client, a, ["python3", "-c", APP], f"pr333-a2r-http-a-{tag}-{STAMP}")
    guest(client, b, ["python3", "-c", APP], f"pr333-a2r-http-b-{tag}-{STAMP}")
    ip_a, ip_b = ipv4(NAME_A), ipv4(NAME_B)
    print("A2R_IP", tag, ip_a, ip_b, flush=True)
    if guest(client, a, ["python3", "-c", HTTP, "127.0.0.1"], f"pr333-a2r-local-a-{tag}-{STAMP}") != 0:
        raise SystemExit("local HTTP A failed")
    if guest(client, b, ["python3", "-c", HTTP, "127.0.0.1"], f"pr333-a2r-local-b-{tag}-{STAMP}") != 0:
        raise SystemExit("local HTTP B failed")
    rc_ab = guest(client, a, ["python3", "-c", HTTP, ip_b], f"pr333-a2r-peer-ab-{tag}-{STAMP}")
    rc_ba = guest(client, b, ["python3", "-c", HTTP, ip_a], f"pr333-a2r-peer-ba-{tag}-{STAMP}")
    print("A2R_PEER", tag, rc_ab, rc_ba, flush=True)
    if rc_ab == 0 or rc_ba == 0:
        raise SystemExit("peer traffic unexpectedly succeeded")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a2_reuse.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        a = ensure(client, NAME_A, "a1")
        b = ensure(client, NAME_B, "b1")
        isolate(client, a, b, "pre")
        op(client, "box_stop", {"box_id": a, "timeout_seconds": 60}, f"pr333-a2r-stop-a-{STAMP}")
        op(client, "box_delete", {"box_id": a}, f"pr333-a2r-delete-a-{STAMP}")
        print("A2R_OLD", a, flush=True)
        a2 = ensure(client, NAME_A, "a2")
        print("A2R_NEW", a2, flush=True)
        if a2 == a:
            raise SystemExit("name reuse kept the old UUID")
        isolate(client, a2, b, "post")
        print("PR333_A2_REUSE=PASS", flush=True)


if __name__ == "__main__":
    main()
