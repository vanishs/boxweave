#!/usr/bin/env python3
"""A2 name reuse on the d1f5cb76 installed lab.

Creates a dedicated pair, proves isolation, deletes one Box, recreates
the same name, and requires a new UUID with peer denial still in force.
Does not touch the retained A2 isolation pair. Pins the d1f5cb76 candidate.
Cleans up the dedicated pair after the reuse check.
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
NAME_A = "pr333-d1f5-a2r-a"
NAME_B = "pr333-d1f5-a2r-b"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5a2r"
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
import sys,urllib.request
try:
    urllib.request.urlopen("http://%s:18080/" % sys.argv[1], timeout=3).read()
except OSError:
    sys.exit(7)
"""


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A2_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a2", agent_ref="pr333-owner")).structured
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


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def ensure(client: LoopbackMCP, name: str, suffix: str) -> str:
    existing = listed(client).get(name)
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
        f"pr333-a2r-create-{suffix}-{STAMP}",
    )
    created_id = created.get("box_uuid") or created.get("box_id")
    if not created_id:
        created_id = box_id(listed(client)[name])
    print("A2R_CREATED", name, created_id, flush=True)
    return created_id


def isolate(client: LoopbackMCP, a: str, b: str, tag: str) -> None:
    op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a2r-ready-a-{tag}-{STAMP}")
    op(client, "box_wait_ready", {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a2r-ready-b-{tag}-{STAMP}")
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


def cleanup(client: LoopbackMCP, name: str, suffix: str) -> None:
    row = listed(client).get(name)
    if not row:
        return
    bid = box_id(row)
    status = (row.get("status") or row.get("native_state") or "").lower()
    if status == "running":
        op(client, "box_stop", {"box_id": bid, "timeout_seconds": 60}, f"pr333-a2r-cleanup-stop-{suffix}-{STAMP}")
    op(client, "box_delete", {"box_id": bid}, f"pr333-a2r-cleanup-del-{suffix}-{STAMP}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a2_reuse.py --exact-installed-lab")
    pin()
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
        cleanup(client, NAME_A, "a")
        cleanup(client, NAME_B, "b")
        print("PR333_A2_REUSE=PASS", flush=True)


if __name__ == "__main__":
    main()
