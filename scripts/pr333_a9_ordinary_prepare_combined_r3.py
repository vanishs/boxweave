#!/usr/bin/env python3
"""Finish the combined Peer+Forward ordinary-prepare case on v1.7.1.

The first combined attempt created both Boxes, enabled autostart and
granted the Peer, then failed to publish Forward because host port 18181
was already used. A later autostart-on update is refused while that grant
is live. This run reuses the Boxes, keeps autostart if already enabled,
republishes Forward on 18182, then records ordinary stop and autostart-off.
It does not call Incus stop or revoke the grant.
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
    RECEIPT,
    attempt,
    ensure_box,
    snapshot,
    succeed,
)

NAMES = ("pr333-a9m-comb-src", "pr333-a9m-comb-dst")
PORT = 18182
LISTEN = r"""
import socket,subprocess,sys
s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
try:
    s.bind(("127.0.0.1",18182)); s.close()
except OSError:
    raise SystemExit(0)
subprocess.Popen([sys.executable,"-c",
"import socket,threading\n"
"s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
"s.bind((\"127.0.0.1\",18182));s.listen(8)\n"
"while True:\n"
" c,_=s.accept();c.sendall(b\"A9M\");c.close()"],
stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
stderr=subprocess.DEVNULL,start_new_session=True)
"""


def ensure_running_autostart(client: LoopbackMCP, name: str, box_id: str) -> dict:
    succeed(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a9m-combined-r3-ready-{name}-20261220",
    )
    before = snapshot(client, box_id)
    print("A9M_STATE", json.dumps(before, sort_keys=True, default=str), flush=True)
    if before.get("autostart") != "true":
        try:
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": True},
                f"pr333-a9m-combined-r3-autostart-on-{name}-20261220",
            )
        except MCPToolError as err:
            print("A9M_AUTOSTART_ON_REFUSED", name, str(err), flush=True)
            raise
    return snapshot(client, box_id)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_ordinary_prepare_combined_r3.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9M_BUILD", json.dumps(info, sort_keys=True), flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        ids = {
            name: ensure_box(client, name, f"pr333-a9m-combined-r3-create-{name}-20261220")
            for name in NAMES
        }
        prepared = {name: ensure_running_autostart(client, name, box_id) for name, box_id in ids.items()}
        print("A9M_PREPARED", json.dumps(prepared, sort_keys=True, default=str), flush=True)
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": ids[NAMES[0]], "target_box_id": ids[NAMES[1]], "allow": True},
            "pr333-a9m-combined-r3-grant-20261220",
        )
        succeed(
            client,
            "box_exec",
            {"box_id": ids[NAMES[0]], "argv": ["python3", "-c", LISTEN]},
            "pr333-a9m-combined-r3-listen-20261220",
        )
        succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": ids[NAMES[0]],
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": PORT},
                    "connect": {"type": "tcp", "port": PORT},
                },
            },
            "pr333-a9m-combined-r3-forward-20261220",
        )
        before = {name: snapshot(client, box_id) for name, box_id in ids.items()}
        print("A9M_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        results = []
        for name, box_id in ids.items():
            results.append(
                attempt(
                    client,
                    "box_update",
                    {"box_id": box_id, "boot.autostart": False},
                    f"pr333-a9m-combined-r3-autostart-off-{name}-20261220",
                )
            )
            results.append(
                attempt(
                    client,
                    "box_stop",
                    {"box_id": box_id, "timeout_seconds": 30},
                    f"pr333-a9m-combined-r3-stop-{name}-20261220",
                )
            )
        after = {name: snapshot(client, box_id) for name, box_id in ids.items()}
        print("A9M_AFTER", json.dumps(after, sort_keys=True, default=str), flush=True)
        blocked = [
            name
            for name, row in after.items()
            if row.get("native_state") != "Stopped" or row.get("autostart") != "false"
        ]
        report = {
            "case": "combined",
            "port": PORT,
            "build": info,
            "ids": ids,
            "prepared": prepared,
            "before": before,
            "results": results,
            "after": after,
            "blocked": blocked,
        }
        Path("/root/pr333/a9m-combined.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, default=str) + "\n"
        )
        if blocked:
            print("PR333_A9_ORDINARY_PREPARE=OPEN", json.dumps(blocked), flush=True)
            raise SystemExit(2)
        print("PR333_A9_ORDINARY_PREPARE=PASS", flush=True)


if __name__ == "__main__":
    main()
