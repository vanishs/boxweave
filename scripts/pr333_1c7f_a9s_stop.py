#!/usr/bin/env python3
"""Stop retained A9 Shares Boxes after packet checks.

Uses a fresh idempotency stamp so a prior stop receipt is not reused.
Does not grant, revoke, start, or change identity.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import listed_boxes, op  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
STAMP = "20261221q"
NAMES = (
    "pr333-a9s-ga",
    "pr333-a9s-gb",
    "pr333-a9s-ra",
    "pr333-a9s-rb",
)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a9s_stop.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        for name in NAMES:
            box = boxes[name]
            state = str(box.get("native_state") or box.get("state") or "").lower()
            print(f"A9S_STATE {name} {state} {box.get('box_id')}", flush=True)
            if state == "running":
                op(client, "box_stop", {"box_id": box["box_id"]}, f"pr333-a9s-stop-{name}-{STAMP}")
        boxes = listed_boxes(client)
        for name in NAMES:
            box = boxes[name]
            state = str(box.get("native_state") or box.get("state") or "").lower()
            autostart = str(box.get("boot.autostart") or box.get("autostart") or "").lower()
            print(f"A9S_AFTER {name} {state} autostart={autostart}", flush=True)
            if state == "running":
                raise SystemExit(f"{name} still running")
        print("PR333_A9S_STOP=PASS", flush=True)


if __name__ == "__main__":
    main()
