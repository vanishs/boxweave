#!/usr/bin/env python3
"""Stop running retained A9 Boxes on HEAD after preserved-grant packets.

Uses a fresh inner stamp so earlier stop receipts cannot be replayed.
Does not revoke confirmed Peers or delete Forwards.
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

RECEIPT = Path("/root/pr333/a9.receipt")
STAMP = "20261220st2"


def listed_boxes(client: LoopbackMCP) -> list[dict]:
    found: list[dict] = []
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        found.extend(page.get("boxes") or [])
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9st2")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def snapshot(client: LoopbackMCP, box_id: str) -> dict:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
    box = got.get("box") or got
    sections = got.get("sections") or {}
    return {
        "box_id": box.get("box_id") or box_id,
        "name": box.get("name"),
        "native_state": box.get("native_state"),
        "autostart": (box.get("native_options") or {}).get("boot.autostart"),
        "peers": (sections.get("peers") or {}).get("data"),
        "forwards": (sections.get("forwards") or {}).get("data"),
    }


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_stop_running_head_r2.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9ST_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("lan_protocol") != "scoped-lan-v1":
        raise SystemExit("HEAD stop helper requires scoped-lan-v1")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        before = [snapshot(client, box["box_id"]) for box in listed_boxes(client)]
        print("A9ST_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        confirmed = []
        for row in before:
            for peer in row.get("peers") or []:
                if isinstance(peer, dict) and peer.get("state") == "CONFIRMED":
                    confirmed.append(peer)
        print("A9ST_CONFIRMED", json.dumps(confirmed, sort_keys=True, default=str), flush=True)
        for row in before:
            if row.get("autostart") != "false":
                succeed(
                    client,
                    "box_update",
                    {"box_id": row["box_id"], "boot.autostart": False},
                    f"pr333-a9st2-autostart-off-{row['name']}-{STAMP}",
                )
            if row.get("native_state") != "Stopped":
                succeed(
                    client,
                    "box_stop",
                    {"box_id": row["box_id"], "timeout_seconds": 30},
                    f"pr333-a9st2-stop-{row['name']}-{STAMP}",
                )
        after = [snapshot(client, box["box_id"]) for box in listed_boxes(client)]
        print("A9ST_AFTER", json.dumps(after, sort_keys=True, default=str), flush=True)
        for row in after:
            if row.get("native_state") != "Stopped" or row.get("autostart") != "false":
                raise SystemExit(f"{row.get('name')} not stopped with autostart false")
        live_confirmed = []
        for row in after:
            for peer in row.get("peers") or []:
                if isinstance(peer, dict) and peer.get("state") == "CONFIRMED":
                    live_confirmed.append(
                        (peer.get("source_box_id"), peer.get("target_box_id"), peer.get("state"))
                    )
        if not live_confirmed:
            raise SystemExit("confirmed grant was not preserved across HEAD stop")
        print("A9ST_PRESERVED", json.dumps(sorted(set(live_confirmed))), flush=True)
        print("PR333_A9_STOP_RUNNING_HEAD=PASS", flush=True)


if __name__ == "__main__":
    main()
