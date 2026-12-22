#!/usr/bin/env python3
"""Finish A5 stop-before-delete after DELETE_REQUIRES_STOPPED was admitted.

The previous run observed original adc9d2738dd18a7908868cf20b4c3379 FAILED
with error_class DELETE_REQUIRES_STOPPED. This helper does not retry that
running delete. It requires D still Running, then ordinary stop and delete,
native absence and revoked rows. It also revokes leftover A->B if still
desired.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a5.receipt"
NAME_A = "pr333-bb2f-a5a"
NAME_B = "pr333-bb2f-a5b"
NAME_D = "pr333-bb2f-a5d"
PROJECT = "user-1001"
STAMP = "20261221bb2fa5r6"
EXPECT_SHA = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_COMMIT = "bb2f0294562df7d4973d6b8dfe0f398ff144c61a"
RUNNING_DELETE = "adc9d2738dd18a7908868cf20b4c3379"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A5_PIN", json.dumps({"sha256": sha, "commit": info.get("commit")}), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned bb2f0294 candidate")


def running(native: str) -> bool:
    return any(line.startswith("Status:") and "RUNNING" in line.upper() for line in native.splitlines())


def stopped(native: str) -> bool:
    return any(line.startswith("Status:") and "STOPPED" in line.upper() for line in native.splitlines())


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a5")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def listed(client: LoopbackMCP) -> dict:
    boxes = {}
    cursor = None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for row in page.get("boxes") or []:
            boxes[row.get("name")] = row
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    data = ((got.get("sections") or {}).get("peers") or {}).get("data") or []
    print("PEERS", box_id, json.dumps(data, sort_keys=True, default=str), flush=True)
    return data


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_bb2f_a5_stop_delete_r4.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        failed = client.operation_get(RUNNING_DELETE)
        print("RUNNING_DELETE_ORIGINAL", json.dumps({
            "operation_id": failed.get("operation_id"),
            "state": failed.get("state"),
            "error_class": failed.get("error_class"),
            "native_operation_id": failed.get("native_operation_id"),
            "action": failed.get("action"),
        }, sort_keys=True), flush=True)
        if failed.get("state") != "FAILED" or failed.get("error_class") != "DELETE_REQUIRES_STOPPED":
            raise SystemExit("running delete original was not DELETE_REQUIRES_STOPPED")
        if failed.get("native_operation_id"):
            raise SystemExit("running delete original unexpectedly recorded a native receipt")
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        d = boxes[NAME_D]["box_id"]
        native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_D], text=True)
        print("D_NATIVE_AFTER_REFUSED_DELETE", [line for line in native.splitlines() if line.startswith("Status:")], flush=True)
        if not running(native):
            raise SystemExit("D left Running state after refused delete")
        rows = peers(client, a)
        leftover_d = [row for row in rows if row.get("target_box_id") == d and row.get("desired")]
        if leftover_d:
            raise SystemExit("D grant still desired before stop/delete")
        op(client, "box_stop", {"box_id": d}, f"pr333-a5-stop-d-{STAMP}")
        native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_D], text=True)
        print("D_NATIVE_AFTER_STOP", [line for line in native.splitlines() if line.startswith("Status:")], flush=True)
        if not stopped(native):
            raise SystemExit("D was not Stopped before ordinary delete")
        op(client, "box_delete", {"box_id": d}, f"pr333-a5-delete-d-stopped-{STAMP}")
        if NAME_D in listed(client):
            raise SystemExit("D remained in box_list after stopped delete")
        absent = subprocess.run(["incus", "--project", PROJECT, "info", NAME_D], text=True, capture_output=True)
        print("D_NATIVE_ABSENCE", absent.returncode, (absent.stderr or absent.stdout)[:240], flush=True)
        if absent.returncode == 0:
            raise SystemExit("D still present natively after delete")
        rows = peers(client, a)
        leftover = [row for row in rows if row.get("target_box_id") == d and row.get("desired")]
        if leftover:
            raise SystemExit("desired grant remained after D delete")
        if NAME_B in boxes:
            b = boxes[NAME_B]["box_id"]
            still = [row for row in rows if row.get("target_box_id") == b and row.get("desired")]
            if still:
                op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, f"pr333-a5-revoke-ab-{STAMP}")
        print("FINAL_PEERS", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)
        print("PR333_BB2F_A5_STOP_DELETE=PASS", flush=True)


if __name__ == "__main__":
    main()
