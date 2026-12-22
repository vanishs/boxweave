#!/usr/bin/env python3
"""Finish combined ordinary prepare using the already confirmed Peer grant.

The original combined grant remains live on both NIC ACLs. A later grant
with a new key failed pre-dispatch, so this run observes the existing
allow rules, publishes Forward on 18182, then records ordinary stop and
autostart-off. It does not revoke the grant or call Incus stop.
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
from pr333_a9_ordinary_prepare import (  # noqa: E402
    RECEIPT,
    attempt,
    ensure_box,
    snapshot,
    succeed,
)

NAMES = ("pr333-a9m-comb-src", "pr333-a9m-comb-dst")
PROJECT = "user-1001"
PORT = 18182
SRC_IP = "10.175.140.37"
DST_IP = "10.175.140.233"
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


def acl_text(name: str) -> str:
    raw = subprocess.check_output(
        ["incus", "config", "show", name, "--project", PROJECT, "--expanded"],
        text=True,
    )
    acl = ""
    for line in raw.splitlines():
        if line.strip().startswith("security.acls:"):
            acl = line.split(":", 1)[1].strip()
            break
    if not acl:
        raise SystemExit(f"missing ACL for {name}")
    shown = subprocess.check_output(["incus", "network", "acl", "show", acl], text=True)
    print("A9M_ACL_HAS_PEER", name, SRC_IP in shown and DST_IP in shown, flush=True)
    return shown


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_ordinary_prepare_combined_r4.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9M_BUILD", json.dumps(info, sort_keys=True), flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        ids = {
            name: ensure_box(client, name, f"pr333-a9m-combined-r4-create-{name}-20261220")
            for name in NAMES
        }
        for name, box_id in ids.items():
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9m-combined-r4-ready-{name}-20261220",
            )
            state = snapshot(client, box_id)
            print("A9M_STATE", json.dumps(state, sort_keys=True, default=str), flush=True)
            if state.get("autostart") != "true" or state.get("native_state") != "Running":
                raise SystemExit(f"{name} not running with autostart")
        src_acl = acl_text(NAMES[0])
        dst_acl = acl_text(NAMES[1])
        if SRC_IP not in src_acl or DST_IP not in src_acl or SRC_IP not in dst_acl or DST_IP not in dst_acl:
            raise SystemExit("combined Peer ACL allow rules missing")
        succeed(
            client,
            "box_exec",
            {"box_id": ids[NAMES[0]], "argv": ["python3", "-c", LISTEN]},
            "pr333-a9m-combined-r4-listen-20261220",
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
            "pr333-a9m-combined-r4-forward-20261220",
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
                    f"pr333-a9m-combined-r4-autostart-off-{name}-20261220",
                )
            )
            results.append(
                attempt(
                    client,
                    "box_stop",
                    {"box_id": box_id, "timeout_seconds": 30},
                    f"pr333-a9m-combined-r4-stop-{name}-20261220",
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
            "before": before,
            "results": results,
            "after": after,
            "blocked": blocked,
            "grant_observe": "existing ACL allow retained",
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
