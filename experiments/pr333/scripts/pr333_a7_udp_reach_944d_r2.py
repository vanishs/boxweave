#!/usr/bin/env python3
"""Prove A7 nested-guest UDP reachability to an outside observer address.

Temporarily enables Internet on the forbidden guest, copies the observer
helper, sends a short control burst, then restores the denied policy.
Does not reboot the lab.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a7.receipt"
NAME_A = "pr333-a7-a"
PROJECT = "user-1001"
OBSERVER = Path("/root/pr333/lan_boot_observer.py")
STAMP = "20261221s"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a7")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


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


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 5 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit(
            "usage: pr333_a7_udp_reach_944d.py --exact-installed-lab IP PORT TOKEN"
        )
    ip, port, token = sys.argv[2], sys.argv[3], sys.argv[4]
    if not OBSERVER.is_file():
        raise SystemExit("lan_boot_observer.py missing")
    token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token_from_receipt(RECEIPT), allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if NAME_A not in boxes:
            raise SystemExit("pr333-a7-a missing")
        ident = box_id(boxes[NAME_A])
        print("A7_A", ident, flush=True)
        op(client, "box_update", {"box_id": ident, "internet": True}, f"pr333-a7-reach-inet-on-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a7-reach-ready-on-{STAMP}",
        )
        subprocess.check_call(
            ["incus", "--project", PROJECT, "file", "push", str(OBSERVER), f"{NAME_A}/root/lan_boot_observer.py"]
        )
        proc = subprocess.run(
            [
                "incus",
                "--project",
                PROJECT,
                "exec",
                NAME_A,
                "--",
                "python3",
                "/root/lan_boot_observer.py",
                "control",
                ip,
                port,
                token,
                "--seconds",
                "8",
            ],
            text=True,
            capture_output=True,
        )
        print(proc.stdout, end="", flush=True)
        print("A7_REACH_RC", proc.returncode, flush=True)
        if proc.stderr:
            print("A7_REACH_STDERR", proc.stderr, flush=True)
        op(client, "box_update", {"box_id": ident, "internet": False}, f"pr333-a7-reach-inet-off-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a7-reach-ready-off-{STAMP}",
        )
        print("PR333_A7_UDP_REACH=DONE", flush=True)


if __name__ == "__main__":
    main()
