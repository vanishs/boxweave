#!/usr/bin/env python3
"""PR #333 A9 retained Forward admission barrier.

Creates one autostart-off Box, starts it, installs a live network Forward,
then attempts ordinary stop. A live Forward is expected to refuse stop.
Does not force Incus power, edit SQLite, or delete the Forward after a
refusal. Leaves the fixture for later --require forward capture only if
a supported stopped autostart-off state is reached.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/power.receipt")
IMAGE = "boxweave-ubuntu-24.04"
NAME = "pr333-a9f"
STAMP = "20261221c7ff"
LISTEN = 18194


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9f")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def attempt(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    try:
        reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9f")).structured
    except MCPToolError as err:
        rec = {"tool": name, "admitted": False, "diagnostic": err.diagnostic, "message": str(err)[:240]}
        print("A9F_REFUSAL", json.dumps(rec, sort_keys=True, default=str), flush=True)
        return rec
    op_id = reply.get("operation_id")
    if not op_id:
        rec = {"tool": name, "admitted": True, "reply_keys": sorted(reply)}
        print("A9F_REPLY", json.dumps(rec, sort_keys=True), flush=True)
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
    print("A9F_OP", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a9_retain_forward.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        existing = listed_boxes(client).get(NAME)
        if existing:
            box_id = existing["box_id"]
            print(f"A9F_REUSE {NAME} {box_id}", flush=True)
        else:
            created = succeed(
                client,
                "box_create",
                {
                    "name": NAME,
                    "cpu": 1,
                    "memory_mib": 512,
                    "disk_gib": 4,
                    "image": IMAGE,
                    "internet": False,
                    "start": False,
                    "boot.autostart": False,
                },
                f"pr333-a9f-create-{STAMP}",
            )
            box_id = created.get("box_uuid") or created.get("box_id")
            if not box_id:
                raise SystemExit("create missing box id")
        current = listed_boxes(client)[NAME]
        state = str(current.get("native_state") or current.get("state") or "").lower()
        if state != "running":
            succeed(client, "box_start", {"box_id": box_id}, f"pr333-a9f-start-{STAMP}")
        succeed(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a9f-ready-{STAMP}",
        )
        succeed(
            client,
            "box_exec",
            {
                "box_id": box_id,
                "argv": [
                    "python3",
                    "-c",
                    "import socket,subprocess,sys\n"
                    "s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
                    "try:\n"
                    f"    s.bind(('127.0.0.1',{LISTEN})); s.close()\n"
                    "except OSError:\n"
                    "    raise SystemExit(0)\n"
                    "subprocess.Popen([sys.executable,'-c',"
                    f"'import socket,threading\\n"
                    f"s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
                    f"s.bind((\\\"127.0.0.1\\\",{LISTEN}));s.listen(8)\\n"
                    "while True:\\n"
                    " c,_=s.accept();c.sendall(b\\\"A9F\\\");c.close()'],"
                    "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,"
                    "stderr=subprocess.DEVNULL,start_new_session=True)\n",
                ],
            },
            f"pr333-a9f-listen-{STAMP}",
        )
        succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": box_id,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": LISTEN},
                    "connect": {"type": "tcp", "port": LISTEN},
                },
            },
            f"pr333-a9f-forward-{STAMP}",
        )
        rec = attempt(
            client,
            "box_stop",
            {"box_id": box_id, "timeout_seconds": 30},
            f"pr333-a9f-stop-{STAMP}",
        )
        after = listed_boxes(client)[NAME]
        native = str(after.get("native_state") or after.get("state") or "")
        autostart = after.get("boot.autostart") or after.get("autostart")
        print(
            f"A9F_AFTER state={native} autostart={autostart} uuid={after.get('box_id')}",
            flush=True,
        )
        refused = rec.get("admitted") is False or rec.get("state") not in (None, "SUCCEEDED")
        text = json.dumps(rec, default=str)
        if refused and "DEPENDENCY_REVIEW_REQUIRED" in text and native.lower() == "running":
            print("PR333_A9_RETAIN_FORWARD=BLOCKED live_forward_fences_ordinary_stop", flush=True)
            return
        if native.lower() == "stopped":
            print("PR333_A9_RETAIN_FORWARD=STOPPED_FIXTURE", flush=True)
            return
        raise SystemExit(f"unexpected Forward stop outcome {rec} state={native}")


if __name__ == "__main__":
    main()
