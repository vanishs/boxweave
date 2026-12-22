#!/usr/bin/env python3
"""A5 concurrent delete while an unrelated restart is in flight on bb2f0294.

Starts the retained A/B pair if needed, grants A->B, creates disposable C,
admits restart of B, overlaps delete of C, and records the original outcomes.
RESOURCE_BUSY is polled against the restart original; the same delete key is
retried only when the first attempt was NOT_ADMITTED. Does not replay a
conflicted key, force power, or edit SQLite.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a5.receipt"
NAME_A = "pr333-bb2f-a5a"
NAME_B = "pr333-bb2f-a5b"
NAME_C = "pr333-bb2f-a5f"
IMAGE = "local:boxweave-ubuntu-24.04"
STAMP = "20261221bb2fa5d"
EXPECT_SHA = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_COMMIT = "bb2f0294562df7d4973d6b8dfe0f398ff144c61a"
TCP_SERVER = r"""
import socket, threading
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18155)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        def hold(conn):
            try:
                conn.sendall(b"A5CONB")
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
    s=socket.create_connection((sys.argv[1],18155), timeout=3)
except OSError:
    sys.exit(7)
got=s.recv(16)
sys.exit(0 if got==b"A5CONB" else 8)
"""


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A5_PIN", json.dumps({"sha256": sha, "commit": info.get("commit")}), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned bb2f0294 candidate")


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-bb2f", agent_ref="pr333-owner")
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def admit(client: LoopbackMCP, name: str, args: dict, key: str) -> str:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-bb2f", agent_ref="pr333-owner")
    ).structured
    print(name, "ADMITTED", reply.get("operation_id"), flush=True)
    return reply["operation_id"]


def finish(client: LoopbackMCP, operation_id: str, label: str) -> dict:
    done = client.poll_operation(operation_id, seconds=180)
    print(label, done["operation_id"], done["state"], done.get("error_class"), flush=True)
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


def native_state(name: str) -> str:
    return subprocess.check_output(
        ["incus", "list", "--project", "user-1001", name, "-c", "s", "--format", "csv"],
        text=True,
    ).strip()


def ensure_running(client: LoopbackMCP, name: str, box_id: str, stamp: str) -> None:
    state = str(listed(client)[name].get("native_state") or "").lower()
    if state != "running":
        op(client, "box_start", {"box_id": box_id}, f"pr333-a5c-start-{name[-3:]}-{stamp}")
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a5c-ready-{name[-3:]}-{stamp}",
    )


def restore(client: LoopbackMCP, a: str, b: str) -> None:
    for row in peers(client, a):
        target = row.get("target_box_id")
        if row.get("desired") and target:
            op(
                client,
                "box_peer_set",
                {"source_box_id": a, "target_box_id": target, "allow": False},
                f"pr333-a5c-cleanup-revoke-{target[:8]}-{STAMP}",
            )
    leftover = listed(client).get(NAME_C)
    if leftover:
        state = str(leftover.get("native_state") or "").lower()
        if state == "running":
            op(client, "box_stop", {"box_id": leftover["box_id"]}, f"pr333-a5c-cleanup-stop-c-{STAMP}")
        op(client, "box_delete", {"box_id": leftover["box_id"]}, f"pr333-a5c-cleanup-delete-c-{STAMP}")
    for name, box_id in ((NAME_A, a), (NAME_B, b)):
        if str(listed(client).get(name, {}).get("native_state") or "").lower() == "running":
            op(client, "box_stop", {"box_id": box_id}, f"pr333-a5c-cleanup-stop-{name[-3:]}-{STAMP}")
    print("PEERS_AFTER", peers(client, a), flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_bb2f_a5_concurrent_delete.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    concurrent_ok = False
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("PAIR", a, b, "PEERS", peers(client, a), flush=True)
        try:
            ensure_running(client, NAME_A, a, STAMP)
            ensure_running(client, NAME_B, b, STAMP)
            for row in peers(client, a):
                target = row.get("target_box_id")
                if row.get("desired") and target:
                    op(
                        client,
                        "box_peer_set",
                        {"source_box_id": a, "target_box_id": target, "allow": False},
                        f"pr333-a5c-pre-revoke-{target[:8]}-{STAMP}",
                    )
            guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5c-tcp-b-{STAMP}")
            time.sleep(1)
            ip_b = ipv4(NAME_B)
            deny0 = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5c-deny0-{STAMP}")
            if deny0[0] == 0:
                raise SystemExit("peer still reachable before grant")
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, f"pr333-a5c-grant-b-{STAMP}")
            allow = guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5c-allow-{STAMP}")
            if allow[0] != 0:
                raise SystemExit("grant positive control failed")
            if NAME_C in listed(client):
                raise SystemExit("unexpected leftover C")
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
                f"pr333-a5c-create-c-{STAMP}",
            )
            c = listed(client)[NAME_C]["box_id"]
            print("C_ID", c, "CREATE", created["operation_id"], flush=True)
            op(
                client,
                "box_wait_ready",
                {"box_id": c, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a5c-ready-c-{STAMP}",
            )
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": True}, f"pr333-a5c-grant-c-{STAMP}")
            rst_id = admit(client, "box_start", {"box_id": b, "mode": "restart"}, f"pr333-a5c-restart-b-{STAMP}")
            delete_key = f"pr333-a5c-delete-c-{STAMP}"
            try:
                del_id = admit(client, "box_delete", {"box_id": c}, delete_key)
            except MCPToolError as exc:
                diagnostic = getattr(exc, "diagnostic", {}) or {}
                print("DELETE_REFUSED", exc, diagnostic, flush=True)
                print("C_STATE_AFTER_REFUSAL", native_state(NAME_C), flush=True)
                code = diagnostic.get("code")
                admission = diagnostic.get("admission")
                original = ((diagnostic.get("next_action") or {}).get("operation_id")) or rst_id
                if code != "RESOURCE_BUSY" or admission != "NOT_ADMITTED":
                    finish(client, rst_id, "restart-b-after-delete-refuse")
                    raise SystemExit(f"concurrent delete refused with {code or 'unknown'}")
                if original != rst_id:
                    print("RESOURCE_BUSY_ORIGINAL", original, "EXPECTED", rst_id, flush=True)
                finish(client, rst_id, "restart-b-after-busy")
                print("RESOURCE_BUSY_DISTINCT_FROM_DELETE_REQUIRES_STOPPED", flush=True)
                del_id = admit(client, "box_delete", {"box_id": c}, delete_key)
            rst = finish(client, rst_id, "restart-b")
            deleted = finish(client, del_id, "delete-c")
            print("C_STATE_AFTER", native_state(NAME_C) if NAME_C in listed(client) else "ABSENT", flush=True)
            if rst["state"] != "SUCCEEDED":
                raise SystemExit("restart original did not succeed")
            if deleted["state"] != "SUCCEEDED":
                print("DELETE_ORIGINAL", json.dumps(deleted, default=str)[:500], flush=True)
                raise SystemExit("concurrent delete original did not succeed")
            op(
                client,
                "box_wait_ready",
                {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a5c-ready-b-after-{STAMP}",
            )
            guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5c-tcp-b-after-{STAMP}")
            time.sleep(1)
            still = guest(client, a, ["python3", "-c", FRESH_TCP, ipv4(NAME_B)], f"pr333-a5c-allow-after-delete-{STAMP}")
            if still[0] != 0:
                raise SystemExit("unrelated grant lost after concurrent restart/delete")
            if listed(client).get(NAME_C):
                raise SystemExit("disposable C still present")
            concurrent_ok = True
        finally:
            restore(client, a, b)
    if concurrent_ok:
        print("PR333_A5_CONCURRENT_DELETE=PASS", flush=True)
    else:
        print("PR333_A5_CONCURRENT_DELETE=OPEN", flush=True)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
