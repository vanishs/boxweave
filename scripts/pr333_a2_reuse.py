#!/usr/bin/env python3
"""PR #333 A2 delete and reuse the original Box name with a new UUID.

Requires the installed A2 pair. Deletes pr333-a2-a, recreates the same
name, then requires default isolation against the remaining peer.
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
    nic_acl,
    op,
)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_reuse.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        old = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print(f"A2_REUSE_OLD {old}", flush=True)
        if boxes[NAME_A].get("native_state") != "Stopped":
            op(client, "box_stop", {"box_id": old}, "pr333-a2-stop-a-before-delete-20261220b")
        op(client, "box_delete", {"box_id": old}, "pr333-a2-delete-a-20261220b")
        created = op(
            client,
            "box_create",
            {
                "name": NAME_A,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": "local:boxweave-ubuntu-24.04",
                "internet": True,
                "start": True,
            },
            "pr333-a2-recreate-a-20261220b",
        )
        new = created.get("box_uuid") or created.get("box_id")
        if not new or new == old:
            raise SystemExit(f"recreate missing new uuid old={old} new={new}")
        print(f"A2_REUSE_NEW {new}", flush=True)
        op(
            client,
            "box_wait_ready",
            {"box_id": new, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
            "pr333-a2-recreate-ready-a-20261220b",
        )
        op(
            client,
            "box_wait_ready",
            {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
            "pr333-a2-recreate-ready-b-20261220b",
        )
        ensure_http(client, new, "areuseb")
        ensure_http(client, b, "breuseb")
        nic_acl(NAME_A)
        nic_acl(NAME_B)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2_REUSE_ADDR a={new} {ip_a} b={b} {ip_b}", flush=True)
        guest(client, new, HTTP, "pr333-a2-reuse-deny-a-to-b-20261220b", ip_b, expected=7)
        guest(client, b, HTTP, "pr333-a2-reuse-deny-b-to-a-20261220b", ip_a, expected=7)
        guest(client, new, HTTP, "pr333-a2-reuse-local-a-20261220b", "127.0.0.1")
        guest(client, b, HTTP, "pr333-a2-reuse-local-b-20261220b", "127.0.0.1")
        print("PR333_A2_REUSE=PASS", flush=True)


if __name__ == "__main__":
    main()
