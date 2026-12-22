#!/usr/bin/env python3
"""Stop and delete leftover disposable A5 C after DELETE_REQUIRES_STOPPED.

Does not replay the failed original. Confirms A-to-B isolation afterwards.
"""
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
NAME_C = "pr333-a5-c"
STAMP = "20261221c5"
TCP_SERVER = r"""
import socket, threading
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18144)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        try:
            c.sendall(b"A5CON4")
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
    s=socket.create_connection((sys.argv[1],18144), timeout=3)
except OSError:
    sys.exit(7)
got=s.recv(16)
sys.exit(0 if got==b"A5CON4" else 8)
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


def output_text(client: LoopbackMCP, operation_id: str) -> tuple[int, str]:
    import base64

    chunk = client.operation_output(operation_id, stream="stdout")
    text = chunk.get("text") or ""
    if not text and chunk.get("content_base64"):
        text = base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
    return int(chunk.get("exit_code") if chunk.get("exit_code") is not None else -1), text


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str) -> tuple[int, str, str]:
    done = op(client, "box_exec", {"box_id": box_id, "argv": argv, "timeout_ms": 20000}, key)
    code, text = output_text(client, done["operation_id"])
    print("GUEST", done["operation_id"], "exit", code, text, flush=True)
    return code, text, done["operation_id"]


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    return ((got.get("sections") or {}).get("peers") or {}).get("data") or []


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a5_c_cleanup.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("PEERS_BEFORE", peers(client, a), flush=True)
        leftover = boxes.get(NAME_C)
        if leftover:
            c = leftover["box_id"]
            print("C", c, leftover.get("native_state"), flush=True)
            if leftover.get("native_state") != "Stopped":
                op(client, "box_stop", {"box_id": c}, f"pr333-a5-c-stop-{STAMP}")
            op(client, "box_delete", {"box_id": c}, f"pr333-a5-c-delete-{STAMP}")
        if listed(client).get(NAME_C):
            raise SystemExit("disposable C still present")
        guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5-c-cleanup-tcp-{STAMP}")
        time.sleep(1)
        ip_b = subprocess.check_output(
            ["incus", "list", "--project", "user-1001", NAME_B, "-c", "4", "--format", "csv"],
            text=True,
        ).strip().split()[0]
        deny = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-c-cleanup-deny-{STAMP}")
        if deny[0] == 0:
            raise SystemExit("peer still reachable after cleanup")
        print("PEERS_AFTER", peers(client, a), flush=True)
        if any(row.get("desired") for row in peers(client, a)):
            raise SystemExit("grant still desired after cleanup")
    print("PR333_A5_C_CLEANUP=PASS", flush=True)


if __name__ == "__main__":
    main()
