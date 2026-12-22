#!/usr/bin/env python3
"""PR #333 A9 retained-Peer preservation seed on a fresh candidate.

Creates two autostart-off Boxes, starts them, records a confirmed
directional Peer, writes a data marker, captures ledger checkpoints,
then stops both Boxes through ordinary MCP. Does not revoke the grant.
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
from pr333_a2_isolation_v4 import ensure_http  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/power.receipt")
WORK = Path("/root/pr333/a9-ledger")
INVENTORY = Path("/root/pr333/a9-retain.json")
NAME_A = "pr333-a9c-a"
NAME_B = "pr333-a9c-b"
IMAGE = "boxweave-ubuntu-24.04"
MARKER = "pr333-a9-retain-peer"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def ensure_box(client: LoopbackMCP, name: str, key: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        print(f"A9_REUSE {name} {existing['box_id']}", flush=True)
        return existing["box_id"]
    created = op(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": False,
            "start": False,
            "boot.autostart": False,
        },
        key,
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def start_ready(client: LoopbackMCP, box_id: str, suffix: str) -> None:
    current = listed_boxes(client)
    state = ""
    for box in current.values():
        if box.get("box_id") == box_id:
            state = str(box.get("native_state") or box.get("state") or "")
            break
    if state.lower() != "running":
        op(client, "box_start", {"box_id": box_id}, f"pr333-a9c-start-{suffix}-20261221c7fp")
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a9c-ready-{suffix}-20261221c7fp",
    )


def capture(name: str) -> None:
    WORK.mkdir(mode=0o700, exist_ok=True)
    path = WORK / f"{name}.json"
    if path.exists():
        raise SystemExit(f"checkpoint already exists: {path}")
    raw = subprocess.check_output(
        ["python3", "/root/pr333/lan_ledger_check.py", "capture", PROJECT],
        text=True,
    )
    path.write_text(raw)
    os.chmod(path, 0o600)
    print(f"A9_LEDGER_CAPTURE {name} {path}", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] not in (["--exact-installed-lab"], ["--exact-installed-lab", "seed"], ["--exact-installed-lab", "stop"]):
        raise SystemExit("usage: pr333_1c7f_a9_retain_peer.py --exact-installed-lab [seed|stop]")
    action = sys.argv[2] if len(sys.argv) == 3 else "seed"
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if action == "seed":
            a = ensure_box(client, NAME_A, "pr333-a9c-create-a-20261221c7fp")
            b = ensure_box(client, NAME_B, "pr333-a9c-create-b-20261221c7fp")
            start_ready(client, a, "a")
            start_ready(client, b, "b")
            ensure_http(client, a, "a9ca")
            ensure_http(client, b, "a9cb")
            grant = op(
                client,
                "box_peer_set",
                {"source_box_id": a, "target_box_id": b, "allow": True},
                "pr333-a9c-grant-a-to-b-20261221c7fp",
            )
            op(
                client,
                "box_exec",
                {"box_id": a, "argv": ["sh", "-c", f"printf '%s\\n' {MARKER} > /root/{MARKER}"]},
                "pr333-a9c-marker-a-20261221c7fp",
            )
            boxes = listed_boxes(client)
            INVENTORY.write_text(
                json.dumps(
                    {
                        "a": boxes[NAME_A]["box_id"],
                        "b": boxes[NAME_B]["box_id"],
                        "grant": grant["operation_id"],
                        "marker": MARKER,
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            os.chmod(INVENTORY, 0o600)
            capture("before")
            print("PR333_A9_RETAIN_SEED=PASS", flush=True)
            return
        boxes = listed_boxes(client)
        for name, suffix in ((NAME_A, "a"), (NAME_B, "b")):
            box = boxes[name]
            state = str(box.get("native_state") or box.get("state") or "").lower()
            if state == "running":
                op(client, "box_stop", {"box_id": box["box_id"]}, f"pr333-a9c-stop-{suffix}-20261221c7fp")
        capture("stopped")
        print("PR333_A9_RETAIN_STOP=PASS", flush=True)


if __name__ == "__main__":
    main()
