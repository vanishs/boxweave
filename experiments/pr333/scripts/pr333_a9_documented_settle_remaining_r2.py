#!/usr/bin/env python3
"""Documented v1.7.1 settle after populated downgrade historical start refusal.

Ordinary start while a confirmed Peer grant remains is refused. This helper
records remaining claims, settles them with installed v1.7.1 MCP tools, then
ordinary start for historical packet checks is left to a later helper.
Uses a fresh stamp so earlier settle receipts cannot be replayed.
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
STAMP = "20261220sr2"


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9sr2")).structured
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


def live_peers(row: dict) -> list[dict]:
    peers = row.get("peers") or []
    return [p for p in peers if isinstance(p, dict) and p.get("state") not in ("REVOKED", None)]


def live_forwards(row: dict) -> list[dict]:
    forwards = row.get("forwards") or []
    return [f for f in forwards if isinstance(f, dict) and f.get("state") not in ("DELETED", "REVOKED", None)]


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_documented_settle_remaining_r2.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9SR_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("version") != "1.7.1":
        raise SystemExit("documented settle requires installed v1.7.1")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        before = [snapshot(client, box["box_id"]) for box in listed_boxes(client)]
        print("A9SR_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        seen_peers: set[tuple[str, str]] = set()
        seen_forwards: set[str] = set()
        for row in before:
            for peer in live_peers(row):
                src = peer.get("source_box_id")
                dst = peer.get("target_box_id")
                if not src or not dst:
                    raise SystemExit(f"peer missing endpoints: {peer}")
                key = (src, dst)
                if key in seen_peers:
                    continue
                seen_peers.add(key)
                succeed(
                    client,
                    "box_peer_set",
                    {"source_box_id": src, "target_box_id": dst, "allow": False},
                    f"pr333-a9sr2-revoke-{src[:8]}-{dst[:8]}-{STAMP}",
                )
            for fwd in live_forwards(row):
                fwd_id = fwd.get("forward_id")
                if not fwd_id or fwd_id in seen_forwards:
                    continue
                seen_forwards.add(fwd_id)
                succeed(
                    client,
                    "endpoint_forward_delete",
                    {"forward_id": fwd_id},
                    f"pr333-a9sr2-forward-delete-{fwd_id[:8]}-{STAMP}",
                )
        mid = [snapshot(client, box["box_id"]) for box in listed_boxes(client)]
        print("A9SR_SETTLED", json.dumps(mid, sort_keys=True, default=str), flush=True)
        for row in mid:
            if live_peers(row) or live_forwards(row):
                raise SystemExit(f"claims remained after settle: {row}")
        print("PR333_A9_DOCUMENTED_SETTLE_REMAINING=PASS", flush=True)


if __name__ == "__main__":
    main()
