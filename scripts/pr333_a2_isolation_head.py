#!/usr/bin/env python3
"""PR #333 A2 isolation rebind after a HEAD controller change.

Reuses the A2 pair by name. Uses a fresh idempotency stamp so HTTP
responders and packet probes are live observations, not original receipts
from an earlier binary. Requires local HTTP success, both directions
denied, NIC filtering and scoped ACLs.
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
    BIN,
    HTTP,
    NAME_A,
    NAME_B,
    RECEIPT,
    guest,
    instance_ipv4,
    listed_boxes,
    nic_acl,
    op,
    probe_local,
)

STAMP = "20261220h"


def ensure_http(client: LoopbackMCP, box: str, suffix: str) -> None:
    if probe_local(client, box, f"pr333-a2-http-probe-{suffix}-{STAMP}"):
        print(f"A2_HTTP_ALREADY {suffix}", flush=True)
        return
    guest(client, box, APP, f"pr333-a2-http-start-{suffix}-{STAMP}")
    guest(client, box, "import time;time.sleep(1)", f"pr333-a2-http-wait-{suffix}-{STAMP}")
    guest(client, box, HTTP, f"pr333-a2-http-local-{suffix}-{STAMP}", "127.0.0.1")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_isolation_head.py --exact-installed-lab")
    if not Path(BIN).is_file():
        raise SystemExit("installed controller missing")
    if not RECEIPT.exists():
        raise SystemExit("existing A2 receipt missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        boxes = listed_boxes(client)
        if NAME_A not in boxes or NAME_B not in boxes:
            raise SystemExit("A2 pair missing; create it before HEAD rebind")
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        if a == b:
            raise SystemExit("duplicate box uuid")
        print(f"A2_REUSE {NAME_A} {a} {boxes[NAME_A].get('native_state')}", flush=True)
        print(f"A2_REUSE {NAME_B} {b} {boxes[NAME_B].get('native_state')}", flush=True)
        for suffix, box, name in (("a", a, NAME_A), ("b", b, NAME_B)):
            if listed_boxes(client)[name].get("native_state") != "Running":
                op(client, "box_start", {"box_id": box}, f"pr333-a2-start-{suffix}-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
                f"pr333-a2-ready-{suffix}-{STAMP}",
            )
            ensure_http(client, box, suffix)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        nic_acl(NAME_A)
        nic_acl(NAME_B)
        guest(client, a, HTTP, f"pr333-a2-deny-a-to-b-{STAMP}", ip_b, expected=7)
        guest(client, b, HTTP, f"pr333-a2-deny-b-to-a-{STAMP}", ip_a, expected=7)
        guest(client, a, HTTP, f"pr333-a2-local-recheck-a-{STAMP}", "127.0.0.1")
        guest(client, b, HTTP, f"pr333-a2-local-recheck-b-{STAMP}", "127.0.0.1")
        print("PR333_A2_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
