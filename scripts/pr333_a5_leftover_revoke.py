#!/usr/bin/env python3
"""Revoke the leftover A5 grant left when the live-revoke helper stopped at WAN-on.

The combined HEAD helper proved live TCP/UDP revoke, then failed WAN-on
because this lab's reviewed exit does not match the forwarded public route.
This cleanup restores the A2 pair to default deny. It does not toggle
Internet, retry conflicted keys, or print tokens.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import NAME_A, NAME_B, RECEIPT, listed_boxes, op  # noqa: E402


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a5_leftover_revoke.py --exact-installed-lab")
    if not RECEIPT.exists():
        raise SystemExit("A2 receipt missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("A5_LEFTOVER_PAIR", a, b, flush=True)
        op(
            client,
            "box_peer_set",
            {"source_box_id": a, "target_box_id": b, "allow": False},
            "pr333-a5-leftover-revoke-20261221d",
        )
        print("PR333_A5_LEFTOVER_REVOKE=PASS", flush=True)


if __name__ == "__main__":
    main()
