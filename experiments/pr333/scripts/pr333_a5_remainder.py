#!/usr/bin/env python3
"""PR #333 A5 remaining grant-independent internet toggle and lifecycle.

Live TCP/UDP revoke is a separate original. This script first observes any
leftover grant, revokes it, then toggles internet and runs concurrent
restart/update. A later grant confirms internet-off still permits the
approved peer direction.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    NAME_A,
    NAME_B,
    RECEIPT,
    guest,
    instance_ipv4,
    listed_boxes,
    op,
)
from pr333_a5_live_revoke_r4 import (  # noqa: E402
    FRESH_TCP,
    START_TCP,
    START_UDP,
    UDP_PROBE,
    source_allows_peer,
)

WAN = r"""
import http.client,ssl,sys
try:
    c=http.client.HTTPSConnection("example.com", timeout=8, context=ssl.create_default_context())
    c.request("GET","/"); r=c.getresponse(); r.read()
    sys.exit(0 if r.status in (200,301,302) else 8)
except OSError:
    sys.exit(7)
"""


def admit(client: LoopbackMCP, name: str, args: dict, key: str) -> str:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a5")).structured
    print(name, "ADMITTED", reply.get("operation_id"), flush=True)
    return reply["operation_id"]


def finish(client: LoopbackMCP, operation_id: str, label: str) -> dict:
    done = client.poll_operation(operation_id, seconds=180)
    print(label, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{label} original {done['operation_id']} state={done['state']}")
    return done


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a5_remainder.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        for suffix, box in (("a", a), ("b", b)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a5rem-ready-{suffix}-20261220",
            )
        if source_allows_peer():
            op(
                client,
                "box_peer_set",
                {"source_box_id": a, "target_box_id": b, "allow": False},
                "pr333-a5rem-pre-cleanup-revoke-20261220",
            )
        guest(client, a, WAN, "pr333-a5rem-wan-before-20261220")
        op(client, "box_update", {"box_id": a, "internet": False}, "pr333-a5rem-inet-off-20261220")
        guest(client, a, WAN, "pr333-a5rem-wan-off-20261220", expected=7)
        op(client, "box_update", {"box_id": a, "internet": True}, "pr333-a5rem-inet-on-20261220")
        guest(client, a, WAN, "pr333-a5rem-wan-on-20261220")

        start_id = admit(client, "box_start", {"box_id": b, "mode": "restart"}, "pr333-a5rem-restart-b-20261220")
        upd_id = admit(client, "box_update", {"box_id": a, "description": "pr333-a5-concurrent"}, "pr333-a5rem-update-a-20261220")
        finish(client, start_id, "restart-b")
        finish(client, upd_id, "update-a")
        op(
            client,
            "box_wait_ready",
            {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            "pr333-a5rem-ready-b-after-restart-20261220",
        )

        guest(client, b, START_TCP, "pr333-a5rem-tcp-server-20261220")
        guest(client, b, START_UDP, "pr333-a5rem-udp-server-20261220")
        time.sleep(1)
        ip_b = instance_ipv4(NAME_B)
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, "pr333-a5rem-grant-20261220")
        guest(client, a, UDP_PROBE, "pr333-a5rem-udp-allow-20261220", ip_b)
        guest(client, a, FRESH_TCP, "pr333-a5rem-tcp-allow-20261220", ip_b)
        try:
            op(client, "box_update", {"box_id": a, "internet": False}, "pr333-a5rem-inet-off-granted-20261220")
        except Exception as exc:
            print("A5_GRANTED_INTERNET_TOGGLE", type(exc).__name__, exc, flush=True)
            raise
        guest(client, a, WAN, "pr333-a5rem-wan-off-granted-20261220", expected=7)
        guest(client, a, UDP_PROBE, "pr333-a5rem-udp-grant-inet-off-20261220", ip_b)
        guest(client, a, FRESH_TCP, "pr333-a5rem-tcp-grant-inet-off-20261220", ip_b)
        op(client, "box_update", {"box_id": a, "internet": True}, "pr333-a5rem-inet-on-granted-20261220")
        guest(client, a, WAN, "pr333-a5rem-wan-on-granted-20261220")
        guest(client, a, UDP_PROBE, "pr333-a5rem-udp-grant-inet-on-20261220", ip_b)
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, "pr333-a5rem-final-revoke-20261220")
        guest(client, a, UDP_PROBE, "pr333-a5rem-udp-final-deny-20261220", ip_b, expected=7)
        print("PR333_A5_REMAINDER=PASS", flush=True)


if __name__ == "__main__":
    main()
