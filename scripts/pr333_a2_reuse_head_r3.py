#!/usr/bin/env python3
"""PR #333 A2 delete and name reuse on the current HEAD packet lab.

Uses a dedicated pair so the retained A2 isolation Boxes stay intact.
Requires a new UUID, no inherited grant, and denied peer traffic after
reuse. HTTP probe keys use this helper stamp so earlier isolation keys
are not replayed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    APP,
    HTTP,
    RECEIPT,
    guest,
    instance_ipv4,
    listed_boxes,
    nic_acl,
    op,
    probe_local,
)

NAME_A = "pr333-a2r-a"
NAME_B = "pr333-a2r-b"
STAMP = "20261220r3"
IMAGE = "local:boxweave-ubuntu-24.04"


def ensure(client: LoopbackMCP, name: str, suffix: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        print(f"A2R_REUSE {name} {existing['box_id']}", flush=True)
        return existing["box_id"]
    created = op(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": True,
            "start": True,
        },
        f"pr333-a2r-create-{suffix}-{STAMP}",
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def ensure_http(client: LoopbackMCP, box: str, suffix: str) -> None:
    if probe_local(client, box, f"pr333-a2r-http-probe-{suffix}-{STAMP}"):
        print(f"A2R_HTTP_ALREADY {suffix}", flush=True)
        return
    guest(client, box, APP, f"pr333-a2r-http-start-{suffix}-{STAMP}")
    guest(client, box, "import time;time.sleep(1)", f"pr333-a2r-http-wait-{suffix}-{STAMP}")
    guest(client, box, HTTP, f"pr333-a2r-http-local-{suffix}-{STAMP}", "127.0.0.1")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_reuse_head_r3.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        a = ensure(client, NAME_A, "a")
        b = ensure(client, NAME_B, "b")
        for suffix, box, name in (("a", a, NAME_A), ("b", b, NAME_B)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a2r-ready-{suffix}-{STAMP}",
            )
            ensure_http(client, box, suffix)
            nic_acl(name)
        old = a
        print("A2R_OLD", old, flush=True)
        if listed_boxes(client)[NAME_A].get("native_state") != "Stopped":
            op(client, "box_stop", {"box_id": old}, f"pr333-a2r-stop-a-{STAMP}")
        op(client, "box_delete", {"box_id": old}, f"pr333-a2r-delete-a-{STAMP}")
        created = op(
            client,
            "box_create",
            {
                "name": NAME_A,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": True,
                "start": True,
            },
            f"pr333-a2r-recreate-a-{STAMP}",
        )
        new = created.get("box_uuid") or created.get("box_id")
        print("A2R_NEW", new, flush=True)
        if not new or new == old:
            raise SystemExit("name reuse did not allocate a new UUID")
        op(
            client,
            "box_wait_ready",
            {"box_id": new, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a2r-ready-new-{STAMP}",
        )
        ensure_http(client, new, "anew")
        nic_acl(NAME_A)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2R_ADDR a={ip_a} b={ip_b}", flush=True)
        guest(client, new, HTTP, f"pr333-a2r-deny-a-to-b-{STAMP}", ip_b, expected=7)
        guest(client, b, HTTP, f"pr333-a2r-deny-b-to-a-{STAMP}", ip_a, expected=7)
        guest(client, new, HTTP, f"pr333-a2r-local-a-{STAMP}", "127.0.0.1")
        guest(client, b, HTTP, f"pr333-a2r-local-b-{STAMP}", "127.0.0.1")
        print("PR333_A2_REUSE=PASS", flush=True)


if __name__ == "__main__":
    main()
