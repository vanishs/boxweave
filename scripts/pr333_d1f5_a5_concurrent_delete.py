#!/usr/bin/env python3
"""A5 concurrent delete while an unrelated restart is in flight on d1f5cb76.

Creates a dedicated A/B pair, grants A->B, creates disposable C, admits
restart of B, overlaps delete of C, and records the original outcomes.
RESOURCE_BUSY is polled against the restart original; the same delete key
is retried only when the first attempt was NOT_ADMITTED. Does not touch
the retained A2 isolation pair, replay a conflicted key, force power, or
edit SQLite. Pins the d1f5cb76 candidate. Does not print tokens.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
NAME_A = "pr333-d1f5-a5d-a"
NAME_B = "pr333-d1f5-a5d-b"
NAME_C = "pr333-d1f5-a5d-c"
RETAINED = {"pr333-d1f5-a2-a", "pr333-d1f5-a2-b"}
IMAGE = "boxweave-ubuntu-24.04"
PROJECT = "user-1001"
STAMP = "20261222d1f5a5d"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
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
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def incus(args: list[str]) -> str:
    env = dict(os.environ)
    env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True, env=env)


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a5", agent_ref="pr333-owner")
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def admit(client: LoopbackMCP, name: str, args: dict, key: str) -> str:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a5", agent_ref="pr333-owner")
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


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def output_text(client: LoopbackMCP, operation_id: str) -> tuple[int, str]:
    chunk = client.operation_output(operation_id, stream="stdout")
    text = chunk.get("text") or ""
    if not text and chunk.get("content_base64"):
        text = base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
    return int(chunk.get("exit_code") if chunk.get("exit_code") is not None else -1), text


def guest(client: LoopbackMCP, target: str, argv: list[str], key: str) -> tuple[int, str, str]:
    done = op(client, "box_exec", {"box_id": target, "argv": argv, "timeout_ms": 20000}, key)
    code, text = output_text(client, done["operation_id"])
    print("GUEST", done["operation_id"], "exit", code, text, flush=True)
    return code, text, done["operation_id"]


def ipv4(name: str) -> str:
    return incus(["list", name, "-c", "4", "--format", "csv"]).strip().split()[0]


def peers(client: LoopbackMCP, target: str) -> list:
    got = client.call("box_get", {"box_id": target, "include": ["peers"]}).structured
    data = ((got.get("sections") or {}).get("peers") or {}).get("data") or []
    print("PEERS", target, json.dumps(data, sort_keys=True, default=str), flush=True)
    return data


def native_state(name: str) -> str:
    return incus(["list", name, "-c", "s", "--format", "csv"]).strip()


def ensure_box(client: LoopbackMCP, name: str, suffix: str) -> str:
    if name in RETAINED:
        raise SystemExit("refusing to reuse retained A2 isolation names")
    boxes = listed(client)
    if name in boxes:
        raise SystemExit(f"{name} already exists; refuse recreate")
    created = op(
        client,
        "box_create",
        {
            "name": name,
            "image": IMAGE,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "internet": False,
            "start": True,
        },
        f"pr333-a5c-create-{suffix}-{STAMP}",
    )
    created_id = created.get("box_uuid") or created.get("box_id") or box_id(listed(client)[name])
    print("CREATED", name, created["operation_id"], created_id, flush=True)
    op(
        client,
        "box_wait_ready",
        {"box_id": created_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a5c-ready-{suffix}-{STAMP}",
    )
    return created_id


def restore(client: LoopbackMCP) -> None:
    boxes = listed(client)
    a_row = boxes.get(NAME_A)
    if a_row:
        a = box_id(a_row)
        for row in peers(client, a):
            target = row.get("target_box_id")
            state = str(row.get("state") or "")
            if row.get("desired") and target and state != "REVOKED":
                op(
                    client,
                    "box_peer_set",
                    {"source_box_id": a, "target_box_id": target, "allow": False},
                    f"pr333-a5c-cleanup-revoke-{str(target)[:8]}-{STAMP}",
                )
    boxes = listed(client)
    for name in (NAME_C, NAME_A, NAME_B):
        row = boxes.get(name)
        if not row:
            continue
        ident = box_id(row)
        if str(row.get("native_state") or "").lower() == "running":
            op(client, "box_stop", {"box_id": ident}, f"pr333-a5c-cleanup-stop-{name[-1]}-{STAMP}")
        op(client, "box_delete", {"box_id": ident}, f"pr333-a5c-cleanup-delete-{name[-1]}-{STAMP}")
    leftover = listed(client)
    for name in RETAINED:
        if name not in leftover:
            raise SystemExit(f"retained isolation Box {name} disappeared")
        print("RETAINED", name, leftover[name].get("native_state"), flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a5_concurrent_delete.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    concurrent_ok = False
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        try:
            a = ensure_box(client, NAME_A, "a")
            b = ensure_box(client, NAME_B, "b")
            print("PAIR", a, b, flush=True)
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
            c = ensure_box(client, NAME_C, "c")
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
            restore(client)
    if concurrent_ok:
        print("PR333_A5_CONCURRENT_DELETE=PASS", flush=True)
    else:
        print("PR333_A5_CONCURRENT_DELETE=OPEN", flush=True)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
