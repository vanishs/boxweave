#!/usr/bin/env python3
"""Dependency-free ordinary stop and autostart-off control on an installed lab.

Creates one Box with no Peer grant and no Forward, then uses only advertised
MCP stop and autostart-off. Does not call Incus stop, edit the ledger, or
touch existing Peer/Forward cases. Leaves the control Box stopped with
autostart disabled so the other cases stay independent.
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
NAME = "pr333-a9m-control"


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
        "diagnostic": done.get("diagnostic"),
    }
    print("A9M_OP", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def snapshot(client: LoopbackMCP, box_id: str) -> dict:
    got = client.call("box_get", {"box_id": box_id}).structured
    box = got.get("box") or got
    return {
        "box_id": box.get("box_id") or box_id,
        "name": box.get("name"),
        "native_state": box.get("native_state"),
        "autostart": (box.get("native_options") or {}).get("boot.autostart"),
        "internet": box.get("internet"),
    }


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_ordinary_control.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9M_BUILD", json.dumps(info, sort_keys=True), flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        existing = listed_boxes(client).get(NAME)
        if existing:
            box_id = existing["box_id"]
            print(f"A9M_REUSE {NAME} {box_id}", flush=True)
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
                    "internet": True,
                    "start": True,
                    "boot.autostart": True,
                },
                "pr333-a9m-control-create-20261220",
            )
            box_id = created.get("box_uuid") or created.get("box_id")
            if not box_id:
                raise SystemExit("create control missing box id")
        succeed(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            "pr333-a9m-control-ready-20261220",
        )
        succeed(
            client,
            "box_update",
            {"box_id": box_id, "boot.autostart": True},
            "pr333-a9m-control-autostart-on-20261220",
        )
        current = listed_boxes(client)[NAME]
        if current.get("native_state") != "Running":
            succeed(client, "box_start", {"box_id": box_id}, "pr333-a9m-control-start-20261220")
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                "pr333-a9m-control-reready-20261220",
            )
        before = snapshot(client, box_id)
        print("A9M_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        results = [
            attempt(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": False},
                "pr333-a9m-control-autostart-off-20261220",
            ),
            attempt(
                client,
                "box_stop",
                {"box_id": box_id, "timeout_seconds": 30},
                "pr333-a9m-control-stop-20261220",
            ),
        ]
        after = snapshot(client, box_id)
        print("A9M_AFTER", json.dumps(after, sort_keys=True, default=str), flush=True)
        blocked = after.get("native_state") != "Stopped" or after.get("autostart") != "false"
        report = {
            "case": "control",
            "build": info,
            "box_id": box_id,
            "before": before,
            "results": results,
            "after": after,
            "blocked": blocked,
        }
        Path("/root/pr333/a9m-control.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, default=str) + "\n"
        )
        if blocked:
            print("PR333_A9_ORDINARY_CONTROL=OPEN", flush=True)
            raise SystemExit(2)
        print("PR333_A9_ORDINARY_CONTROL=PASS", flush=True)


if __name__ == "__main__":
    main()
