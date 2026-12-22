#!/usr/bin/env python3
"""Documented v1.7.1 maintenance: settle Peer/Forward then ordinary stop.

Creates a dedicated pair, confirms ordinary stop is refused while claims
are live, then revokes the grant and deletes the Forward with installed
MCP tools. After settlement, ordinary autostart-off and stop must succeed.
Does not call Incus stop, edit the ledger, or touch the preserved A9m
Peer/Forward/combined fixtures.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
IMAGE = "local:boxweave-ubuntu-24.04"
SRC = "pr333-a9s-src"
DST = "pr333-a9s-dst"
STAMP = "20261220s"
LISTEN = 18193


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9s")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def attempt(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    try:
        reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9s")).structured
    except MCPToolError as err:
        rec = {"tool": name, "admitted": False, "diagnostic": err.diagnostic, "message": str(err)[:240]}
        print("A9S_REFUSAL", json.dumps(rec, sort_keys=True, default=str), flush=True)
        return rec
    op_id = reply.get("operation_id")
    if not op_id:
        rec = {"tool": name, "admitted": True, "reply_keys": sorted(reply)}
        print("A9S_REPLY", json.dumps(rec, sort_keys=True), flush=True)
        return rec
    done = client.poll_operation(op_id, seconds=240)
    rec = {
        "tool": name,
        "admitted": True,
        "operation_id": op_id,
        "state": done.get("state"),
        "error_class": done.get("error_class"),
        "diagnostic": done.get("diagnostic"),
    }
    print("A9S_OP", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def snapshot(client: LoopbackMCP, box_id: str) -> dict:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
    box = got.get("box") or got
    return {
        "box_id": box.get("box_id") or box_id,
        "name": box.get("name"),
        "native_state": box.get("native_state"),
        "autostart": (box.get("native_options") or {}).get("boot.autostart"),
        "peers": got.get("peers") or box.get("peers"),
        "forwards": got.get("forwards") or box.get("forwards"),
    }


def code_of(rec: dict) -> str:
    diagnostic = rec.get("diagnostic") or {}
    if isinstance(diagnostic, dict):
        return str(diagnostic.get("code") or diagnostic.get("error_class") or rec.get("error_class") or "")
    return str(rec.get("error_class") or "")


def ensure_box(client: LoopbackMCP, name: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        print(f"A9S_REUSE {name} {existing['box_id']}", flush=True)
        return existing["box_id"]
    created = succeed(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": True,
            "start": True,
            "boot.autostart": True,
        },
        f"pr333-a9s-create-{name}-{STAMP}",
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_documented_settle.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9S_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("version") != "1.7.1":
        raise SystemExit("documented settle requires installed v1.7.1")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        src = ensure_box(client, SRC)
        dst = ensure_box(client, DST)
        for name, box_id in ((SRC, src), (DST, dst)):
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9s-ready-{name}-{STAMP}",
            )
            current = listed_boxes(client)[name]
            if current.get("native_state") != "Running":
                succeed(client, "box_start", {"box_id": box_id}, f"pr333-a9s-start-{name}-{STAMP}")
                succeed(
                    client,
                    "box_wait_ready",
                    {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                    f"pr333-a9s-reready-{name}-{STAMP}",
                )
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": True},
                f"pr333-a9s-autostart-on-{name}-{STAMP}",
            )
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": src, "target_box_id": dst, "allow": True},
            f"pr333-a9s-grant-{STAMP}",
        )
        succeed(
            client,
            "box_exec",
            {
                "box_id": src,
                "argv": [
                    "python3",
                    "-c",
                    "import socket,subprocess,sys\n"
                    "s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
                    "try:\n"
                    "    s.bind(('127.0.0.1',18193)); s.close()\n"
                    "except OSError:\n"
                    "    raise SystemExit(0)\n"
                    "subprocess.Popen([sys.executable,'-c',"
                    "'import socket\\n"
                    "s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
                    "s.bind((\\\"127.0.0.1\\\",18193));s.listen(8)\\n"
                    "while True:\\n"
                    " c,_=s.accept();c.sendall(b\\\"A9S\\\");c.close()'],"
                    "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,"
                    "stderr=subprocess.DEVNULL,start_new_session=True)\n",
                ],
            },
            f"pr333-a9s-listen-{STAMP}",
        )
        created_fwd = succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": src,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": LISTEN},
                    "connect": {"type": "tcp", "port": LISTEN},
                },
            },
            f"pr333-a9s-forward-{STAMP}",
        )
        before = {SRC: snapshot(client, src), DST: snapshot(client, dst)}
        print("A9S_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        refused = []
        for name, box_id in ((SRC, src), (DST, dst)):
            rec = attempt(
                client,
                "box_stop",
                {"box_id": box_id, "timeout_seconds": 30},
                f"pr333-a9s-stop-live-{name}-{STAMP}",
            )
            if rec.get("admitted") and rec.get("state") == "SUCCEEDED":
                raise SystemExit(f"{name} ordinary stop succeeded while claims were live")
            if "DEPENDENCY_REVIEW_REQUIRED" not in json.dumps(rec, default=str):
                raise SystemExit(f"{name} live stop did not report DEPENDENCY_REVIEW_REQUIRED: {rec}")
            refused.append(name)
        print("A9S_LIVE_STOP_REFUSED", refused, flush=True)
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": src, "target_box_id": dst, "allow": False},
            f"pr333-a9s-revoke-{STAMP}",
        )
        fwd_id = created_fwd.get("forward_id") or (created_fwd.get("forward") or {}).get("forward_id")
        if not fwd_id:
            got = snapshot(client, src)
            forwards = got.get("forwards") or []
            if isinstance(forwards, dict):
                forwards = forwards.get("items") or forwards.get("forwards") or []
            for row in forwards:
                if isinstance(row, dict) and (row.get("listen") or {}).get("port") == LISTEN:
                    fwd_id = row.get("forward_id") or row.get("id")
                    break
        if not fwd_id:
            raise SystemExit("forward id missing after create")
        succeed(
            client,
            "endpoint_forward_delete",
            {"box_id": src, "forward_id": fwd_id},
            f"pr333-a9s-forward-delete-{STAMP}",
        )
        mid = {SRC: snapshot(client, src), DST: snapshot(client, dst)}
        print("A9S_SETTLED", json.dumps(mid, sort_keys=True, default=str), flush=True)
        for name, box_id in ((SRC, src), (DST, dst)):
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": False},
                f"pr333-a9s-autostart-off-{name}-{STAMP}",
            )
            succeed(
                client,
                "box_stop",
                {"box_id": box_id, "timeout_seconds": 30},
                f"pr333-a9s-stop-settled-{name}-{STAMP}",
            )
        after = {SRC: snapshot(client, src), DST: snapshot(client, dst)}
        print("A9S_AFTER", json.dumps(after, sort_keys=True, default=str), flush=True)
        for name, row in after.items():
            if row.get("native_state") != "Stopped" or row.get("autostart") != "false":
                raise SystemExit(f"{name} not stopped with autostart false after documented settle")
        print("PR333_A9_DOCUMENTED_SETTLE=PASS", flush=True)


if __name__ == "__main__":
    main()
