#!/usr/bin/env python3
"""Read-only inspect of inner packet-lab Operations, Boxes, peers and Forwards.

Does not mutate grants, Forwards, or Box state. Prints sanitized JSON.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
if not RECEIPT.exists():
    RECEIPT = Path("/root/pr333/a2.receipt")


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 2 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a9_inner_op_inspect.py --exact-installed-lab [operation_id ...]")
    token = token_from_receipt(RECEIPT)
    out: dict = {"operations": [], "boxes": {}}
    with LoopbackMCP(token=token, allow_mutations=False, timeout=60) as client:
        for op_id in sys.argv[2:]:
            rec = client.call("operation_get", {"operation_id": op_id}).structured
            op = rec.get("operation") or rec
            out["operations"].append(
                {
                    "operation_id": op_id,
                    "action": op.get("action"),
                    "state": op.get("state"),
                    "error_class": op.get("error_class") or (rec.get("diagnostic") or {}).get("error_class"),
                    "diagnostic": rec.get("diagnostic"),
                    "resources": op.get("resources"),
                }
            )
        boxes = listed_boxes(client)
        for name in (
            "pr333-a9h-comb-src",
            "pr333-a9h-comb-dst",
            "pr333-a9h-fwd",
            "pr333-a9h-peer-src",
            "pr333-a9h-peer-dst",
        ):
            if name not in boxes:
                out["boxes"][name] = None
                continue
            detail = client.call(
                "box_get",
                {"box_id": boxes[name]["box_id"], "include": ["peers", "forwards"]},
            ).structured
            current = detail.get("box") or {}
            sections = detail.get("sections") or {}
            out["boxes"][name] = {
                "box_id": boxes[name]["box_id"],
                "native_state": current.get("native_state"),
                "autostart": (current.get("native_options") or {}).get("boot.autostart"),
                "peers": (sections.get("peers") or {}).get("data"),
                "forwards": (sections.get("forwards") or {}).get("data"),
            }
        host = client.call("host_status", {}).structured
        peer_cap = host.get("scoped_peer_capacity") or {}
        out["peer_capacity"] = {
            k: peer_cap.get(k)
            for k in (
                "retained_directions",
                "remaining_directions",
                "active_directions",
                "revoked_directions",
                "pending_or_unknown",
            )
        }
    print(json.dumps(out, indent=2, sort_keys=True, default=str))
    print("PR333_A9_INNER_INSPECT=RECORDED")


if __name__ == "__main__":
    main()
