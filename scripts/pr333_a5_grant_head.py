#!/usr/bin/env python3
"""PR #333 A5 directional Peer grant and revoke HEAD rebind.

Requires an installed scoped-lan-v1 controller and the A2 pair with HTTP
responders. Grants A to B, requires the approved direction and reverse
denial, then revokes and requires both directions denied again.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    HTTP,
    NAME_A,
    NAME_B,
    RECEIPT,
    ensure_http,
    guest,
    instance_ipv4,
    listed_boxes,
    op,
)


def peer_state(client: LoopbackMCP, box_id: str) -> dict:
    got = client.call("box_get", {"box_id": box_id}).structured
    print("A5_BOX_GET", box_id, got.get("peers") or got.get("peer_grants") or got, flush=True)
    return got


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a5_grant_head.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        for suffix, box, name in (("a", a, NAME_A), ("b", b, NAME_B)):
            if boxes[name].get("native_state") != "Running":
                op(client, "box_start", {"box_id": box}, f"pr333-a5-start-{suffix}-20261220i")
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
                f"pr333-a5-ready-{suffix}-20261220i",
            )
            ensure_http(client, box, suffix + "g")
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A5_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        guest(client, a, HTTP, "pr333-a5-pre-deny-a-to-b-20261220i", ip_b, expected=7)
        guest(client, b, HTTP, "pr333-a5-pre-deny-b-to-a-20261220i", ip_a, expected=7)
        op(
            client,
            "box_peer_set",
            {"source_box_id": a, "target_box_id": b, "allow": True},
            "pr333-a5-grant-a-to-b-20261220i",
        )
        peer_state(client, a)
        peer_state(client, b)
        guest(client, a, HTTP, "pr333-a5-allow-a-to-b-20261220i", ip_b)
        guest(client, b, HTTP, "pr333-a5-deny-b-to-a-20261220i", ip_a, expected=7)
        op(
            client,
            "box_peer_set",
            {"source_box_id": a, "target_box_id": b, "allow": False},
            "pr333-a5-revoke-a-to-b-20261220i",
        )
        peer_state(client, a)
        peer_state(client, b)
        guest(client, a, HTTP, "pr333-a5-post-deny-a-to-b-20261220i", ip_b, expected=7)
        guest(client, b, HTTP, "pr333-a5-post-deny-b-to-a-20261220i", ip_a, expected=7)
        guest(client, a, HTTP, "pr333-a5-local-a-20261220i", "127.0.0.1")
        guest(client, b, HTTP, "pr333-a5-local-b-20261220i", "127.0.0.1")
        print("PR333_A5_GRANT_REVOKE=PASS", flush=True)


if __name__ == "__main__":
    main()
