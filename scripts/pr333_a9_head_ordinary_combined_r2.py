#!/usr/bin/env python3
"""Candidate-side combined Peer+Forward ordinary stop after confirmed grant.

The first grant already succeeded. A second allow on a CONFIRMED pair is
refused before dispatch, so this helper reuses the live grant, publishes
Host loopback 18192, then requires autostart-off and stop to refuse while
the Forward claim lives. Does not revoke, delete Forwards, or call Incus.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a9_ordinary_prepare import RECEIPT, listed_boxes, snapshot, succeed  # noqa: E402

STAMP = "20261220m"
SRC = "pr333-a9h-comb-src"
DST = "pr333-a9h-comb-dst"
HOST_PORT = 18192
GUEST_PORT = 18191


def raw_call(client: LoopbackMCP, name: str, args: dict) -> dict:
    result = client._request("tools/call", {"name": name, "arguments": args})
    body = ((result.get("_meta") or {}).get("io.boxweave.error") or {})
    content = result.get("content") or []
    text = ""
    if content and isinstance(content[0], dict):
        text = str(content[0].get("text") or "")[:240]
    rec = {
        "tool": name,
        "is_error": result.get("isError") is True,
        "code": body.get("code"),
        "category": body.get("category"),
        "admission": body.get("admission"),
        "message": (body.get("message") or text)[:240],
        "structured": result.get("structuredContent"),
    }
    print(
        "A9H_RAW",
        json.dumps({k: rec[k] for k in rec if k != "structured"}, sort_keys=True),
        flush=True,
    )
    return rec


def attempt_raw(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    rec = raw_call(client, name, dict(args, idempotency_key=key, work_ref="pr333-a9"))
    structured = rec.get("structured") or {}
    op_id = structured.get("operation_id") if isinstance(structured, dict) else None
    if rec["is_error"] or not op_id:
        rec["admitted"] = False
        return rec
    done = client.poll_operation(op_id, seconds=240)
    rec.update(
        {
            "admitted": True,
            "operation_id": op_id,
            "state": done.get("state"),
            "error_class": done.get("error_class"),
        }
    )
    print(
        "A9H_OP",
        json.dumps(
            {k: rec[k] for k in ("tool", "operation_id", "state", "error_class")},
            sort_keys=True,
        ),
        flush=True,
    )
    return rec


def peer_state(client: LoopbackMCP, box_id: str) -> list:
    detail = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
    return ((detail.get("sections") or {}).get("peers") or {}).get("data") or []


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_head_ordinary_combined_r2.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9H_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("lan_protocol") != "scoped-lan-v1":
        raise SystemExit("candidate protocol missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if SRC not in boxes or DST not in boxes:
            raise SystemExit("combined Boxes missing")
        ids = {SRC: boxes[SRC]["box_id"], DST: boxes[DST]["box_id"]}
        print("A9H_REUSE", json.dumps(ids, sort_keys=True), flush=True)
        for name, box_id in ids.items():
            current = listed_boxes(client)[name]
            if current.get("native_state") != "Running":
                succeed(client, "box_start", {"box_id": box_id}, f"pr333-a9hc2-start-{name}-{STAMP}")
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9hc2-ready-{name}-{STAMP}",
            )
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": True},
                f"pr333-a9hc2-autostart-on-{name}-{STAMP}",
            )
        peers = peer_state(client, ids[SRC])
        confirmed = [
            row
            for row in peers
            if row.get("source_box_id") == ids[SRC]
            and row.get("target_box_id") == ids[DST]
            and row.get("state") == "CONFIRMED"
        ]
        if not confirmed:
            succeed(
                client,
                "box_peer_set",
                {"source_box_id": ids[SRC], "target_box_id": ids[DST], "allow": True},
                f"pr333-a9hc2-grant-{STAMP}",
            )
        else:
            print("A9H_GRANT_REUSE CONFIRMED", json.dumps(confirmed, sort_keys=True), flush=True)
        succeed(
            client,
            "box_exec",
            {
                "box_id": ids[SRC],
                "argv": [
                    "python3",
                    "-c",
                    "import socket,subprocess,sys\n"
                    f"s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
                    f"try:\n    s.bind(('127.0.0.1',{GUEST_PORT})); s.close()\n"
                    "except OSError:\n    raise SystemExit(0)\n"
                    "subprocess.Popen([sys.executable,'-c',"
                    f"'import socket,threading\\n"
                    f"s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
                    f"s.bind((\\\"127.0.0.1\\\",{GUEST_PORT}));s.listen(8)\\n"
                    "while True:\\n"
                    " c,_=s.accept();c.sendall(b\\\"A9HC\\\");c.close()'],"
                    "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,"
                    "stderr=subprocess.DEVNULL,start_new_session=True)\n",
                ],
            },
            f"pr333-a9hc2-listen-{STAMP}",
        )
        created = attempt_raw(
            client,
            "endpoint_forward_create",
            {
                "box_id": ids[SRC],
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": HOST_PORT},
                    "connect": {"type": "tcp", "port": GUEST_PORT},
                },
            },
            f"pr333-a9hc2-forward-{STAMP}",
        )
        if created.get("is_error") or created.get("state") != "SUCCEEDED":
            raise SystemExit("combined Forward create failed")
        before = {name: snapshot(client, box_id) for name, box_id in ids.items()}
        for name, box_id in ids.items():
            detail = client.call(
                "box_get", {"box_id": box_id, "include": ["peers", "forwards"]}
            ).structured
            sections = detail.get("sections") or {}
            before[name]["peers"] = (sections.get("peers") or {}).get("data")
            before[name]["forwards"] = (sections.get("forwards") or {}).get("data")
        print("A9H_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        results = []
        for name, box_id in ids.items():
            results.append(
                attempt_raw(
                    client,
                    "box_update",
                    {"box_id": box_id, "boot.autostart": False},
                    f"pr333-a9hc2-autostart-off-{name}-{STAMP}",
                )
            )
            results.append(
                attempt_raw(
                    client,
                    "box_stop",
                    {"box_id": box_id, "timeout_seconds": 30},
                    f"pr333-a9hc2-stop-{name}-{STAMP}",
                )
            )
        after = {name: snapshot(client, box_id) for name, box_id in ids.items()}
        print("A9H_AFTER", json.dumps(after, sort_keys=True, default=str), flush=True)
        blocked = [
            name
            for name, row in after.items()
            if row.get("native_state") != "Stopped" or row.get("autostart") != "false"
        ]
        report = {
            "case": "combined",
            "build": info,
            "ids": ids,
            "forward": created,
            "before": before,
            "results": results,
            "after": after,
            "blocked": blocked,
        }
        Path("/root/pr333/a9h-combined.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, default=str) + "\n"
        )
        if not blocked:
            raise SystemExit("combined ordinary stop succeeded while Forward claim lived")
        print("PR333_A9_HEAD_ORDINARY=FORWARD_FENCED", json.dumps(blocked), flush=True)


if __name__ == "__main__":
    main()
