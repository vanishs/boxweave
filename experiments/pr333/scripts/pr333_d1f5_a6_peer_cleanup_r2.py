#!/usr/bin/env python3
"""Stop and delete leftover A6 Peer-retention probes on the d1f5cb76 lab.

Inspects current Peer rows first. Revokes A->B only when a confirmed grant
is still present. An already-revoked grant is recorded and cleanup continues.
Only touches pr333-d1f5-a6-peer-a and pr333-d1f5-a6-peer-b. Does not replay
failed originals. Pins the d1f5cb76 candidate. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
NAME_A = "pr333-d1f5-a6-peer-a"
NAME_B = "pr333-d1f5-a6-peer-b"
STAMP = "20261222d1f5a6pc2"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A6_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def listed(client: LoopbackMCP) -> dict:
    boxes = {}
    cursor = None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for row in page.get("boxes") or page.get("items") or []:
            boxes[row.get("name")] = row
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def peers(client: LoopbackMCP, source_id: str) -> list:
    got = client.call("box_get", {"box_id": source_id, "include": ["peers"]}).structured
    data = ((got.get("sections") or {}).get("peers") or {}).get("data") or []
    print("PEERS", json.dumps(data, sort_keys=True, default=str), flush=True)
    return data


def confirmed(rows: list, target: str) -> bool:
    return any(row.get("target_box_id") == target and row.get("desired") and row.get("state") == "CONFIRMED" for row in rows)


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a6", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], done.get("error_class"), flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a6_peer_cleanup_r2.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        unexpected = sorted(name for name in boxes if name not in {NAME_A, NAME_B})
        if unexpected:
            raise SystemExit(f"unexpected nested boxes present: {unexpected}")
        a = box_id(boxes[NAME_A]) if NAME_A in boxes else None
        b = box_id(boxes[NAME_B]) if NAME_B in boxes else None
        print("LEFTOVER", a, b, flush=True)
        if a and b:
            rows = peers(client, a)
            if confirmed(rows, b):
                op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, f"pr333-a6pc2-revoke-{STAMP}")
            else:
                print("A6_GRANT_ALREADY_ABSENT", flush=True)
        for name, stamp in ((NAME_A, f"a-{STAMP}"), (NAME_B, f"b-{STAMP}")):
            boxes = listed(client)
            if name not in boxes:
                print("ABSENT", name, flush=True)
                continue
            probe_id = box_id(boxes[name])
            status = (boxes[name].get("status") or boxes[name].get("native_state") or "").lower()
            print("CLEAN", name, probe_id, status, flush=True)
            if status == "running":
                op(client, "box_stop", {"box_id": probe_id}, f"pr333-a6pc2-stop-{stamp}")
            op(client, "box_delete", {"box_id": probe_id}, f"pr333-a6pc2-del-{stamp}")
        boxes = listed(client)
        leftover = [name for name in (NAME_A, NAME_B) if name in boxes]
        if leftover:
            raise SystemExit(f"probes remained: {leftover}")
        print("PR333_A6_PEER_CLEANUP=PASS", flush=True)


if __name__ == "__main__":
    main()
