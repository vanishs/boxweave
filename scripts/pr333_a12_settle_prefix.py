#!/usr/bin/env python3
"""Settle leftover A12 Boxes after an interrupted timing cycle.

Revokes the consecutive grant chain when present, then stops the named
Boxes. Does not delete them, so a later same-incarnation regrant can
reuse retained direction rows. Does not touch Boxes outside PREFIX.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import RECEIPT, listed_boxes, op  # noqa: E402


def names(prefix: str, count: int) -> list[str]:
    if count == 2:
        return [f"{prefix}-a", f"{prefix}-b"]
    return [f"{prefix}-{i}" for i in range(count)]


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) not in (4, 5) or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a12_settle_prefix.py --exact-installed-lab COUNT PREFIX [RUN]")
    count = int(sys.argv[2])
    prefix = sys.argv[3]
    run = sys.argv[4] if len(sys.argv) == 5 else "r1"
    if count not in (2, 8) or not prefix.startswith("pr333-a12"):
        raise SystemExit("COUNT must be 2 or 8 and PREFIX must start with pr333-a12")
    if not run.replace("-", "").isalnum() or len(run) > 32:
        raise SystemExit("RUN must be a short alphanumeric token")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        present = [boxes[name] for name in names(prefix, count) if name in boxes]
        if len(present) != count:
            raise SystemExit(f"expected {count} leftover boxes, found {len(present)}")
        ids = [box["box_id"] for box in present]
        for idx in range(count - 1):
            try:
                op(
                    client,
                    "box_peer_set",
                    {
                        "source_box_id": ids[idx],
                        "target_box_id": ids[idx + 1],
                        "allow": False,
                    },
                    f"pr333-a12-settle-revoke-{prefix}-{idx}-{run}",
                )
            except SystemExit as exc:
                print(f"SETTLE_REVOKE_SKIP idx={idx} {exc}", flush=True)
        for idx, box in enumerate(present):
            state = str(box.get("native_state") or box.get("state") or "").lower()
            if state != "stopped":
                op(client, "box_stop", {"box_id": box["box_id"]}, f"pr333-a12-settle-stop-{prefix}-{idx}-{run}")
        status = client.host_status()
        print("PEER_AFTER", status.get("scoped_peer_capacity"), flush=True)
        print(f"PR333_A12_SETTLE=PASS boxes={count} prefix={prefix}", flush=True)


if __name__ == "__main__":
    main()
