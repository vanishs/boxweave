#!/usr/bin/env python3
"""PR #333 A2 stop/start isolation HEAD rebind.

Reuses the retained A2 pair. Fresh stamp avoids replaying earlier
lifecycle originals. Requires both directions denied after restart.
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

STAMP = "20261220j"


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_lifecycle_head.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        if boxes[NAME_A].get("native_state") == "Running":
            op(client, "box_stop", {"box_id": a}, f"pr333-a2-stop-a-{STAMP}")
        if boxes[NAME_B].get("native_state") == "Running":
            op(client, "box_stop", {"box_id": b}, f"pr333-a2-stop-b-{STAMP}")
        op(client, "box_start", {"box_id": a}, f"pr333-a2-restart-a-{STAMP}")
        op(client, "box_start", {"box_id": b}, f"pr333-a2-restart-b-{STAMP}")
        for suffix, box in (("a", a), ("b", b)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
                f"pr333-a2-restart-ready-{suffix}-{STAMP}",
            )
            ensure_http(client, box, suffix + STAMP)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2_RESTART_ADDR a={ip_a} b={ip_b}", flush=True)
        guest(client, a, HTTP, f"pr333-a2-restart-deny-a-to-b-{STAMP}", ip_b, expected=7)
        guest(client, b, HTTP, f"pr333-a2-restart-deny-b-to-a-{STAMP}", ip_a, expected=7)
        guest(client, a, HTTP, f"pr333-a2-restart-local-a-{STAMP}", "127.0.0.1")
        guest(client, b, HTTP, f"pr333-a2-restart-local-b-{STAMP}", "127.0.0.1")
        print("PR333_A2_RESTART_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
