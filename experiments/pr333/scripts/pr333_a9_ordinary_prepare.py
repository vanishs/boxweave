#!/usr/bin/env python3
"""Prove ordinary MCP stop and autostart-off with live Peer/Forward claims.

Uses only advertised MCP tools. Does not call Incus stop, edit the ledger,
or revoke/recreate dependencies. CASE is peer, forward or combined.

Records each supported command, refusal diagnostic and pre/post resource
IDs. A successful stop with autostart disabled is ordinary-procedure
proof. A dependency refusal is recorded and leaves the case OPEN.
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
if not RECEIPT.exists():
    RECEIPT = Path("/root/pr333/a2.receipt")
IMAGE = "local:boxweave-ubuntu-24.04"
CASES = {
    "peer": ("pr333-a9m-peer-src", "pr333-a9m-peer-dst"),
    "forward": ("pr333-a9m-fwd",),
    "combined": ("pr333-a9m-comb-src", "pr333-a9m-comb-dst"),
}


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9m")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def attempt(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    try:
        reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9m")).structured
    except MCPToolError as err:
        rec = {"tool": name, "admitted": False, "diagnostic": err.diagnostic, "message": str(err)}
        print("A9M_REFUSAL", json.dumps(rec, sort_keys=True), flush=True)
        return rec
    op_id = reply.get("operation_id")
    if not op_id:
        rec = {"tool": name, "admitted": True, "reply": reply}
        print("A9M_REPLY", json.dumps(rec, sort_keys=True, default=str), flush=True)
        return rec
    done = client.poll_operation(op_id, seconds=240)
    rec = {
        "tool": name,
        "admitted": True,
        "operation_id": op_id,
        "state": done.get("state"),
        "error_class": done.get("error_class"),
        "next_action": done.get("next_action"),
    }
    print("A9M_OP", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def ensure_box(client: LoopbackMCP, name: str, key: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        print(f"A9M_REUSE {name} {existing['box_id']}", flush=True)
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


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a9_ordinary_prepare.py --exact-installed-lab CASE")
    case = sys.argv[2]
    if case not in CASES:
        raise SystemExit("CASE must be peer, forward or combined")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9M_BUILD", json.dumps(info, sort_keys=True), flush=True)
    token = token_from_receipt(RECEIPT)
    names = CASES[case]
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        ids = {name: ensure_box(client, name, f"pr333-a9m-{case}-create-{name}-20261220") for name in names}
        for name, box_id in ids.items():
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9m-{case}-ready-{name}-20261220",
            )
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": True},
                f"pr333-a9m-{case}-autostart-on-{name}-20261220",
            )
            current = listed_boxes(client)[name]
            if current.get("native_state") != "Running":
                succeed(client, "box_start", {"box_id": box_id}, f"pr333-a9m-{case}-start-{name}-20261220")
                succeed(
                    client,
                    "box_wait_ready",
                    {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                    f"pr333-a9m-{case}-reready-{name}-20261220",
                )
        if case in ("peer", "combined"):
            succeed(
                client,
                "box_peer_set",
                {"source_box_id": ids[names[0]], "target_box_id": ids[names[1]], "allow": True},
                f"pr333-a9m-{case}-grant-20261220",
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
                        "    s.bind(('127.0.0.1',18181)); s.close()\n"
                        "except OSError:\n"
                        "    raise SystemExit(0)\n"
                        "subprocess.Popen([sys.executable,'-c',"
                        "'import socket,threading\\n"
                        "s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
                        "s.bind((\\\"127.0.0.1\\\",18181));s.listen(8)\\n"
                        "while True:\\n"
                        " c,_=s.accept();c.sendall(b\\\"A9M\\\");c.close()'],"
                        "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,"
                        "stderr=subprocess.DEVNULL,start_new_session=True)\n",
                    ],
                },
                f"pr333-a9m-{case}-listen-20261220",
            )
            succeed(
                client,
                "endpoint_forward_create",
                {
                    "box_id": target,
                    "endpoints": {
                        "listen": {"type": "tcp", "address": "127.0.0.1", "port": 18181},
                        "connect": {"type": "tcp", "port": 18181},
                    },
                },
                f"pr333-a9m-{case}-forward-20261220",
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
                    f"pr333-a9m-{case}-autostart-off-{name}-20261220",
                )
            )
            results.append(
                attempt(
                    client,
                    "box_stop",
                    {"box_id": box_id, "timeout_seconds": 30},
                    f"pr333-a9m-{case}-stop-{name}-20261220",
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
            "case": case,
            "build": info,
            "ids": ids,
            "before": before,
            "results": results,
            "after": after,
            "blocked": blocked,
        }
        Path(f"/root/pr333/a9m-{case}.json").write_text(json.dumps(report, indent=2, sort_keys=True, default=str) + "\n")
        if blocked:
            print("PR333_A9_ORDINARY_PREPARE=OPEN", json.dumps(blocked), flush=True)
            raise SystemExit(2)
        print("PR333_A9_ORDINARY_PREPARE=PASS", flush=True)


if __name__ == "__main__":
    main()
