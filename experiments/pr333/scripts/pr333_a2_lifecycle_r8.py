#!/usr/bin/env python3
"""PR #333 A2 stop/start isolation after Box reuse and Incus recovery.

Uses fresh inner idempotency keys so prior lifecycle originals are not
replayed against a new Box UUID.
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


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_lifecycle_r8.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        op(client, "box_stop", {"box_id": a}, "pr333-a2-stop-a-20261220r8")
        op(client, "box_stop", {"box_id": b}, "pr333-a2-stop-b-20261220r8")
        op(client, "box_start", {"box_id": a}, "pr333-a2-restart-a-20261220r8")
        op(client, "box_start", {"box_id": b}, "pr333-a2-restart-b-20261220r8")
        for suffix, box in (("a", a), ("b", b)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4", "ipv6"]},
                f"pr333-a2-restart-ready-{suffix}-20261220r8",
            )
            ensure_http(client, box, suffix + "r8")
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2_RESTART_ADDR a={ip_a} b={ip_b}", flush=True)
        guest(client, a, HTTP, "pr333-a2-restart-deny-a-to-b-20261220r8", ip_b, expected=7)
        guest(client, b, HTTP, "pr333-a2-restart-deny-b-to-a-20261220r8", ip_a, expected=7)
        guest(client, a, HTTP, "pr333-a2-restart-local-a-20261220r8", "127.0.0.1")
        guest(client, b, HTTP, "pr333-a2-restart-local-b-20261220r8", "127.0.0.1")
        print("PR333_A2_RESTART_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
