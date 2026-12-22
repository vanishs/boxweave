#!/usr/bin/env python3
"""Revoke leftover A5 grants on the 1c7f3774 interactive lab and confirm denial."""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a2.receipt"
NAME_A = "pr333-a2-a"
NAME_B = "pr333-a2-b"
STAMP = "20261221z2"
TCP_SERVER = r"""
import socket, threading
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18143)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        try:
            c.sendall(b"A5CON3")
        finally:
            c.close()
serve()
"""
START_TCP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(TCP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
FRESH_TCP = r"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1],18143), timeout=3)
except OSError:
    sys.exit(7)
got=s.recv(16)
sys.exit(0 if got==b"A5CON3" else 8)
"""


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a5", agent_ref="pr333-owner")
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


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


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    return ((got.get("sections") or {}).get("peers") or {}).get("data") or []


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a5_revoke_cleanup.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("PEERS_BEFORE", peers(client, a), flush=True)
        for row in peers(client, a):
            target = row.get("target_box_id")
            if row.get("desired") and target:
                op(
                    client,
                    "box_peer_set",
                    {"source_box_id": a, "target_box_id": target, "allow": False},
                    f"pr333-a5-cleanup-revoke-{target[:8]}-{STAMP}",
                )
        ip_b = subprocess.check_output(
            ["incus", "list", "--project", "user-1001", NAME_B, "-c", "4", "--format", "csv"],
            text=True,
        ).strip().split()[0]
        op(
            client,
            "box_exec",
            {"box_id": b, "argv": ["python3", "-c", START_TCP], "timeout_ms": 15000},
            f"pr333-a5-cleanup-tcp-{STAMP}",
        )
        time.sleep(1)
        done = op(
            client,
            "box_exec",
            {"box_id": a, "argv": ["python3", "-c", FRESH_TCP, ip_b], "timeout_ms": 15000},
            f"pr333-a5-cleanup-deny-{STAMP}",
        )
        out = client.operation_output(done["operation_id"])
        print("DENY_EXIT", out.get("exit_code"), flush=True)
        if int(out.get("exit_code") if out.get("exit_code") is not None else -1) == 0:
            raise SystemExit("peer still reachable after cleanup revoke")
        print("PEERS_AFTER", peers(client, a), flush=True)
        if listed(client).get("pr333-a5-c"):
            raise SystemExit("disposable C still present")
    print("PR333_A5_CLEANUP=PASS", flush=True)


if __name__ == "__main__":
    main()
