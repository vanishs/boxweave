#!/usr/bin/env python3
"""PR #333 A5 remaining grant cases after live revoke and power/update.

Recreates Box B when the previous cascade delete removed it, proves reverse
initiation stays denied, then deletes B while a confirmed grant is active.
The production Delete path must cascade-revoke the grant and leave A isolated.
A later recreate of the same name must not inherit the old grant.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    NAME_A,
    NAME_B,
    RECEIPT,
    ensure_box,
    guest,
    instance_ipv4,
    listed_boxes,
    op,
)
from pr333_a5_live_revoke_r6 import FRESH_TCP, START_TCP, START_UDP, UDP_PROBE  # noqa: E402


def wait_ready(client: LoopbackMCP, box: str, suffix: str) -> None:
    op(
        client,
        "box_wait_ready",
        {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a5r7-ready-{suffix}-20261220r7",
    )


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a5_delete_cascade_r7.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if NAME_A not in boxes:
            raise SystemExit("source Box A missing")
        a = boxes[NAME_A]["box_id"]
        b = ensure_box(client, NAME_B, "pr333-a5r7-recreate-b-20261220r7")
        wait_ready(client, a, "a")
        wait_ready(client, b, "b")
        guest(client, b, START_TCP, "pr333-a5r7-tcp-server-20261220r7")
        guest(client, b, START_UDP, "pr333-a5r7-udp-server-20261220r7")
        guest(client, a, START_TCP, "pr333-a5r7-tcp-server-a-20261220r7")
        guest(client, a, START_UDP, "pr333-a5r7-udp-server-a-20261220r7")
        time.sleep(1)
        ip_a = instance_ipv4(NAME_A)
        ip_b = instance_ipv4(NAME_B)
        guest(client, a, UDP_PROBE, "pr333-a5r7-pre-deny-20261220r7", ip_b, expected=7)
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, "pr333-a5r7-grant-20261220r7")
        guest(client, a, UDP_PROBE, "pr333-a5r7-udp-allow-20261220r7", ip_b)
        guest(client, a, FRESH_TCP, "pr333-a5r7-tcp-allow-20261220r7", ip_b)
        guest(client, b, UDP_PROBE, "pr333-a5r7-reverse-udp-deny-20261220r7", ip_a, expected=7)
        guest(client, b, FRESH_TCP, "pr333-a5r7-reverse-tcp-deny-20261220r7", ip_a, expected=7)
        deleted = op(client, "box_delete", {"box_id": b}, "pr333-a5r7-delete-while-granted-20261220r7")
        print("A5_DELETE_CASCADE", deleted["operation_id"], deleted["state"], flush=True)
        boxes = listed_boxes(client)
        if NAME_B in boxes:
            raise SystemExit("Box B remained after cascade delete")
        if NAME_A not in boxes or boxes[NAME_A]["box_id"] != a:
            raise SystemExit("Box A changed during cascade delete")
        guest(client, a, UDP_PROBE, "pr333-a5r7-after-delete-deny-20261220r7", ip_b, expected=7)
        new_b = ensure_box(client, NAME_B, "pr333-a5r7-reuse-b-20261220r7")
        if new_b == b:
            raise SystemExit("reused Box name kept the deleted UUID")
        wait_ready(client, new_b, "reuse-b")
        guest(client, new_b, START_UDP, "pr333-a5r7-udp-server-reuse-20261220r7")
        time.sleep(1)
        new_ip = instance_ipv4(NAME_B)
        guest(client, a, UDP_PROBE, "pr333-a5r7-reuse-no-inherit-20261220r7", new_ip, expected=7)
        print("PR333_A5_DELETE_CASCADE=PASS", "old", b, "new", new_b, flush=True)


if __name__ == "__main__":
    main()
