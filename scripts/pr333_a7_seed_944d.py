#!/usr/bin/env python3
"""Seed the 944dfc79 A7 packet pair with autostart on the forbidden guest.

Creates two Boxes with no Peer grant. Sets boot.autostart true on the
forbidden sender and false on the local peer. Does not send packets.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a7.receipt"
NAME_A = "pr333-a7-a"
NAME_B = "pr333-a7-b"
IMAGE = "boxweave-ubuntu-24.04"
PROJECT = "user-1001"
STAMP = "20261221s"


def listed_boxes(client: LoopbackMCP) -> dict:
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


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a7")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def ensure(client: LoopbackMCP, name: str, internet: bool, key: str) -> str:
    boxes = listed_boxes(client)
    if name in boxes:
        print("A7_REUSE", name, box_id(boxes[name]), flush=True)
        return box_id(boxes[name])
    created = op(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": internet,
            "start": True,
        },
        key,
    )
    ident = created.get("box_uuid") or created.get("box_id") or box_id(listed_boxes(client)[name])
    op(
        client,
        "box_wait_ready",
        {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        key.replace("-create-", "-ready-"),
    )
    return ident


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a7_seed_944d.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        a = ensure(client, NAME_A, False, f"pr333-a7-create-a-{STAMP}")
        b = ensure(client, NAME_B, False, f"pr333-a7-create-b-{STAMP}")
        print("A7_A", a, flush=True)
        print("A7_B", b, flush=True)
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "set", NAME_A, "boot.autostart=true"]
        )
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "set", NAME_B, "boot.autostart=true"]
        )
        print("A7_AUTOSTART", subprocess.check_output(
            ["incus", "--project", PROJECT, "list", "--format", "csv", "-c", "n,s,config:boot.autostart"],
            text=True,
        ), flush=True)
        print("PR333_A7_SEED=PASS", flush=True)


if __name__ == "__main__":
    main()
