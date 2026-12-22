#!/usr/bin/env python3
"""A5 stop-before-delete after grants are revoked on bb2f0294.

Creates a fresh disposable Box, grants then revokes, requires running
delete to refuse as DELETE_REQUIRES_STOPPED, then ordinary stop and
delete. Confirms native absence and revoked rows. Does not replay the
cascade delete of a still-granted running Box.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a5.receipt"
NAME_A = "pr333-bb2f-a5a"
NAME_C = "pr333-bb2f-a5d"
IMAGE = "boxweave-ubuntu-24.04"
PROJECT = "user-1001"
STAMP = "20261221bb2fa5r3"
EXPECT_SHA = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_COMMIT = "bb2f0294562df7d4973d6b8dfe0f398ff144c61a"
CASCADE_DELETE = "4cd45108d2eefdbfa826385d06c6e2eb"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A5_PIN", json.dumps({"sha256": sha, "commit": info.get("commit")}), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned bb2f0294 candidate")


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a5")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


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
        raise SystemExit("usage: pr333_bb2f_a5_stop_delete.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        cascade = client.operation_get(CASCADE_DELETE)
        print("CASCADE_DELETE_RECEIPT", json.dumps({
            "operation_id": cascade.get("operation_id"),
            "state": cascade.get("state"),
            "native_operation_id": cascade.get("native_operation_id"),
            "action": cascade.get("action"),
        }, sort_keys=True), flush=True)
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        if NAME_C in boxes:
            raise SystemExit("unexpected leftover D")
        created = op(
            client,
            "box_create",
            {
                "name": NAME_C,
                "image": IMAGE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "internet": False,
                "start": True,
                "boot.autostart": False,
            },
            f"pr333-a5-create-d-{STAMP}",
        )
        c = listed(client)[NAME_C]["box_id"]
        print("D_ID", c, "CREATE", created["operation_id"], flush=True)
        op(client, "box_wait_ready", {"box_id": c, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a5-ready-d-{STAMP}")
        native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_C], text=True)
        print("D_NATIVE_BEFORE_DELETE", [line for line in native.splitlines() if line.startswith("Status:")], flush=True)
        if "Status: Running" not in native:
            raise SystemExit("D was not Running before grant/revoke")
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": True}, f"pr333-a5-grant-d-{STAMP}")
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": False}, f"pr333-a5-revoke-d-{STAMP}")
        print("PEERS_AFTER_REVOKE", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)
        try:
            reply = client.call(
                "box_delete",
                {"box_id": c, "idempotency_key": f"pr333-a5-delete-d-running-{STAMP}", "work_ref": "pr333-a5"},
            ).structured
            done = client.poll_operation(reply["operation_id"], seconds=60)
            print("RUNNING_DELETE_ADMITTED", json.dumps(done, default=str), flush=True)
            raise SystemExit("running delete after revoke unexpectedly admitted or succeeded")
        except MCPToolError as exc:
            blob = json.dumps(exc.diagnostic, sort_keys=True, default=str)
            print("RUNNING_DELETE_REFUSED", blob, exc, flush=True)
            if "RESOURCE_BUSY" in blob:
                raise SystemExit("running delete classified as RESOURCE_BUSY")
            if "DELETE_REQUIRES_STOPPED" not in blob:
                raise SystemExit("running delete was not DELETE_REQUIRES_STOPPED")
        native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_C], text=True)
        if "Status: Running" not in native:
            raise SystemExit("D left Running state after refused delete")
        op(client, "box_stop", {"box_id": c}, f"pr333-a5-stop-d-{STAMP}")
        native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_C], text=True)
        print("D_NATIVE_AFTER_STOP", [line for line in native.splitlines() if line.startswith("Status:")], flush=True)
        if "Status: Stopped" not in native:
            raise SystemExit("D was not Stopped before ordinary delete")
        op(client, "box_delete", {"box_id": c}, f"pr333-a5-delete-d-stopped-{STAMP}")
        if NAME_C in listed(client):
            raise SystemExit("D remained in box_list after stopped delete")
        absent = subprocess.run(["incus", "--project", PROJECT, "info", NAME_C], text=True, capture_output=True)
        print("D_NATIVE_ABSENCE", absent.returncode, (absent.stderr or absent.stdout)[:240], flush=True)
        if absent.returncode == 0:
            raise SystemExit("D still present natively after delete")
        rows = peers(client, a)
        leftover = [row for row in rows if row.get("target_box_id") == c and row.get("desired")]
        if leftover:
            raise SystemExit("desired grant remained after D delete")
        print("FINAL_PEERS", json.dumps(rows, sort_keys=True, default=str), flush=True)
        print("PR333_BB2F_A5_STOP_DELETE=PASS", flush=True)


if __name__ == "__main__":
    main()
