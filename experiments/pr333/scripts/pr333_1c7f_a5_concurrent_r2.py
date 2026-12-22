#!/usr/bin/env python3
"""Retry A5 concurrent grant, restart/update and delete with the live schema.

Revokes any leftover grant from the previous helper, then repeats the
concurrent checks. Create uses memory_mib, disk_gib and local image alias.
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
IMAGE = "local:boxweave-ubuntu-24.04"
STAMP = "20261221y"
TCP_SERVER = r"""
import socket, threading
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18142)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        def hold(conn):
            try:
                conn.sendall(b"A5CON2")
                while True:
                    data=conn.recv(16)
                    if not data: break
                    conn.sendall(data)
            except OSError:
                pass
            finally:
                conn.close()
        threading.Thread(target=hold, args=(c,), daemon=True).start()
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
    s=socket.create_connection((sys.argv[1],18142), timeout=3)
except OSError:
    sys.exit(7)
got=s.recv(16)
sys.exit(0 if got==b"A5CON2" else 8)
"""


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a5", agent_ref="pr333-owner")
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def admit(client: LoopbackMCP, name: str, args: dict, key: str) -> str:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a5", agent_ref="pr333-owner")
    ).structured
    print(name, "ADMITTED", reply.get("operation_id"), flush=True)
    return reply["operation_id"]


def finish(client: LoopbackMCP, operation_id: str, label: str) -> dict:
    done = client.poll_operation(operation_id, seconds=180)
    print(label, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{label} original {done['operation_id']} state={done['state']}")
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


def ipv4(name: str) -> str:
    out = subprocess.check_output(
        ["incus", "list", "--project", "user-1001", name, "-c", "4", "--format", "csv"],
        text=True,
    ).strip()
    return out.split()[0]


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    return ((got.get("sections") or {}).get("peers") or {}).get("data") or []


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a5_concurrent_r2.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("PAIR", a, b, "PEERS", peers(client, a), flush=True)
        for row in peers(client, a):
            if row.get("desired") and row.get("target_box_id") == b:
                op(
                    client,
                    "box_peer_set",
                    {"source_box_id": a, "target_box_id": b, "allow": False},
                    f"pr333-a5c2-pre-revoke-{STAMP}",
                )
        guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5c2-tcp-b-{STAMP}")
        time.sleep(1)
        ip_b = ipv4(NAME_B)
        deny0 = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5c2-deny0-{STAMP}")
        if deny0[0] == 0:
            raise SystemExit("peer still reachable before grant")
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, f"pr333-a5c2-grant-{STAMP}")
        allow = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5c2-allow-{STAMP}")
        if allow[0] != 0:
            raise SystemExit("grant positive control failed")
        start_id = admit(client, "box_start", {"box_id": b, "mode": "restart"}, f"pr333-a5c2-restart-b-{STAMP}")
        upd_id = admit(
            client,
            "box_update",
            {"box_id": a, "description": "pr333-a5-concurrent-r2"},
            f"pr333-a5c2-update-a-{STAMP}",
        )
        finish(client, start_id, "restart-b")
        finish(client, upd_id, "update-a")
        op(
            client,
            "box_wait_ready",
            {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a5c2-ready-b-after-{STAMP}",
        )
        guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5c2-tcp-b-after-{STAMP}")
        time.sleep(1)
        ip_b = ipv4(NAME_B)
        after = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5c2-allow-after-{STAMP}")
        if after[0] != 0:
            raise SystemExit("grant lost after concurrent restart/update")
        created = op(
            client,
            "box_create",
            {
                "name": NAME_C,
                "image": IMAGE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "internet": False,
                "start": True,
            },
            f"pr333-a5c2-create-c-{STAMP}",
        )
        boxes = listed(client)
        c = boxes[NAME_C]["box_id"]
        print("C_ID", c, "CREATE", created["operation_id"], flush=True)
        op(
            client,
            "box_wait_ready",
            {"box_id": c, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a5c2-ready-c-{STAMP}",
        )
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": True}, f"pr333-a5c2-grant-c-{STAMP}")
        del_id = admit(client, "box_delete", {"box_id": c}, f"pr333-a5c2-delete-c-{STAMP}")
        upd2 = admit(
            client,
            "box_update",
            {"box_id": a, "description": "pr333-a5-concurrent-delete"},
            f"pr333-a5c2-update-a2-{STAMP}",
        )
        finish(client, del_id, "delete-c")
        finish(client, upd2, "update-a2")
        still = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5c2-allow-b-after-delete-{STAMP}")
        if still[0] != 0:
            raise SystemExit("unrelated grant lost after concurrent delete")
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, f"pr333-a5c2-revoke-{STAMP}")
        deny = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5c2-deny-{STAMP}")
        if deny[0] == 0:
            raise SystemExit("delivery continued after revoke")
        leftover = listed(client).get(NAME_C)
        if leftover:
            raise SystemExit("disposable C still present")
        print("PR333_A5_CONCURRENT=PASS", flush=True)


if __name__ == "__main__":
    main()
