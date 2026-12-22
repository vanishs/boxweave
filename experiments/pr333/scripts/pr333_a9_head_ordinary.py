#!/usr/bin/env python3
"""Candidate-side ordinary stop and autostart-off with live dependencies.

Uses advertised MCP tools only. CASE is peer, forward or combined.
Does not call Incus stop, edit the ledger, or revoke/recreate grants.
HEAD is expected to admit confirmed Peer stop/autostart-off and still
refuse those actions while a live Forward claim exists.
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
from pr333_a9_ordinary_prepare import (  # noqa: E402
    IMAGE,
    RECEIPT,
    attempt,
    listed_boxes,
    snapshot,
    succeed,
)

STAMP = "20261220h"
CASES = {
    "peer": ("pr333-a9h-peer-src", "pr333-a9h-peer-dst"),
    "forward": ("pr333-a9h-fwd",),
    "combined": ("pr333-a9h-comb-src", "pr333-a9h-comb-dst"),
}


def ensure_box(client: LoopbackMCP, name: str, key: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        print(f"A9H_REUSE {name} {existing['box_id']}", flush=True)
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
        key,
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a9_head_ordinary.py --exact-installed-lab CASE")
    case = sys.argv[2]
    if case not in CASES:
        raise SystemExit("CASE must be peer, forward or combined")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9H_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("lan_protocol") != "scoped-lan-v1":
        raise SystemExit("candidate protocol missing")
    token = token_from_receipt(RECEIPT)
    names = CASES[case]
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        ids = {name: ensure_box(client, name, f"pr333-a9h-{case}-create-{name}-{STAMP}") for name in names}
        for name, box_id in ids.items():
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9h-{case}-ready-{name}-{STAMP}",
            )
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": True},
                f"pr333-a9h-{case}-autostart-on-{name}-{STAMP}",
            )
            current = listed_boxes(client)[name]
            if current.get("native_state") != "Running":
                succeed(client, "box_start", {"box_id": box_id}, f"pr333-a9h-{case}-start-{name}-{STAMP}")
                succeed(
                    client,
                    "box_wait_ready",
                    {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                    f"pr333-a9h-{case}-reready-{name}-{STAMP}",
                )
        if case in ("peer", "combined"):
            succeed(
                client,
                "box_peer_set",
                {"source_box_id": ids[names[0]], "target_box_id": ids[names[1]], "allow": True},
                f"pr333-a9h-{case}-grant-{STAMP}",
            )
        if case in ("forward", "combined"):
            target = ids[names[0]]
            succeed(
                client,
                "box_exec",
                {
                    "box_id": target,
                    "argv": [
                        "python3",
                        "-c",
                        "import socket,subprocess,sys\n"
                        "s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
                        "try:\n"
                        "    s.bind(('127.0.0.1',18191)); s.close()\n"
                        "except OSError:\n"
                        "    raise SystemExit(0)\n"
                        "subprocess.Popen([sys.executable,'-c',"
                        "'import socket,threading\\n"
                        "s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
                        "s.bind((\\\"127.0.0.1\\\",18191));s.listen(8)\\n"
                        "while True:\\n"
                        " c,_=s.accept();c.sendall(b\\\"A9H\\\");c.close()'],"
                        "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,"
                        "stderr=subprocess.DEVNULL,start_new_session=True)\n",
                    ],
                },
                f"pr333-a9h-{case}-listen-{STAMP}",
            )
            succeed(
                client,
                "endpoint_forward_create",
                {
                    "box_id": target,
                    "endpoints": {
                        "listen": {"type": "tcp", "address": "127.0.0.1", "port": 18191},
                        "connect": {"type": "tcp", "port": 18191},
                    },
                },
                f"pr333-a9h-{case}-forward-{STAMP}",
            )
        before = {name: snapshot(client, box_id) for name, box_id in ids.items()}
        print("A9H_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        results = []
        for name, box_id in ids.items():
            results.append(
                attempt(
                    client,
                    "box_update",
                    {"box_id": box_id, "boot.autostart": False},
                    f"pr333-a9h-{case}-autostart-off-{name}-{STAMP}",
                )
            )
            results.append(
                attempt(
                    client,
                    "box_stop",
                    {"box_id": box_id, "timeout_seconds": 30},
                    f"pr333-a9h-{case}-stop-{name}-{STAMP}",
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
            "case": case,
            "build": info,
            "ids": ids,
            "before": before,
            "results": results,
            "after": after,
            "blocked": blocked,
        }
        Path(f"/root/pr333/a9h-{case}.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, default=str) + "\n"
        )
        expect_block = case in ("forward", "combined")
        if expect_block:
            if not blocked:
                raise SystemExit(f"{case} ordinary stop succeeded while Forward claim lived")
            print("PR333_A9_HEAD_ORDINARY=FORWARD_FENCED", json.dumps(blocked), flush=True)
            return
        if blocked:
            print("PR333_A9_HEAD_ORDINARY=OPEN", json.dumps(blocked), flush=True)
            raise SystemExit(2)
        print("PR333_A9_HEAD_ORDINARY=PASS", flush=True)


if __name__ == "__main__":
    main()
