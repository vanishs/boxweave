#!/usr/bin/env python3
"""Capture sanitized ordinary-maintenance evidence with live grant inventory.

Records Box IDs, native state, autostart, sectioned Peer and Forward
inventory, and optional stop/autostart-off refusal diagnostics. Uses
boot.autostart. Does not revoke grants, edit the ledger, or print tokens.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
if not RECEIPT.exists():
    RECEIPT = Path("/root/pr333/a2.receipt")
STAMP = "20261220i"


def listed_boxes(client: LoopbackMCP) -> list[dict]:
    found: list[dict] = []
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        found.extend(page.get("boxes") or [])
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def refusal(client: LoopbackMCP, name: str, args: dict) -> dict:
    try:
        reply = client.call(name, args).structured
        op_id = reply.get("operation_id")
        rec = {"tool": name, "admitted": True, "operation_id": op_id, "reply_keys": sorted(reply)}
        if op_id:
            done = client.poll_operation(op_id, seconds=120)
            rec["state"] = done.get("state")
            rec["error_class"] = done.get("error_class")
            rec["diagnostic"] = done.get("diagnostic")
        return rec
    except MCPToolError as exc:
        diagnostic = getattr(exc, "diagnostic", None) or {}
        if not isinstance(diagnostic, dict):
            diagnostic = {}
        return {
            "tool": name,
            "admitted": False,
            "code": diagnostic.get("code") or diagnostic.get("error_class"),
            "category": diagnostic.get("category"),
            "admission": diagnostic.get("admission"),
            "message": str(diagnostic.get("message") or exc)[:240],
            "diagnostic": diagnostic,
        }


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] not in (
        ["--exact-installed-lab"],
        ["--exact-installed-lab", "--probe-refusals"],
    ):
        raise SystemExit("usage: pr333_a9_ordinary_inspect_head.py --exact-installed-lab [--probe-refusals]")
    probe = sys.argv[1:] == ["--exact-installed-lab", "--probe-refusals"]
    info = json.loads(__import__("subprocess").check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    token = token_from_receipt(RECEIPT)
    out: dict = {"build": info, "boxes": [], "refusals": []}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        hs = client.host_status()
        out["host"] = {
            "version": hs.get("version"),
            "commit": hs.get("commit"),
            "ready": hs.get("ready"),
            "peer_capacity": hs.get("scoped_peer_capacity"),
        }
        for box in listed_boxes(client):
            box_id = box["box_id"]
            detail = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
            current = detail.get("box") or {}
            sections = detail.get("sections") or {}
            record = {
                "box_id": box_id,
                "name": current.get("name") or box.get("name"),
                "native_state": current.get("native_state"),
                "autostart": (current.get("native_options") or {}).get("boot.autostart"),
                "internet": current.get("internet"),
                "peers": (sections.get("peers") or {}).get("data"),
                "forwards": (sections.get("forwards") or {}).get("data"),
            }
            out["boxes"].append(record)
            if probe and current.get("native_state") == "Running":
                out["refusals"].append(
                    {
                        "box_id": box_id,
                        "name": record["name"],
                        **refusal(
                            client,
                            "box_update",
                            {
                                "box_id": box_id,
                                "boot.autostart": False,
                                "idempotency_key": f"pr333-a9-inspect-autostart-{box_id[:8]}-{STAMP}",
                                "work_ref": "pr333-a9",
                            },
                        ),
                    }
                )
                out["refusals"].append(
                    {
                        "box_id": box_id,
                        "name": record["name"],
                        **refusal(
                            client,
                            "box_stop",
                            {
                                "box_id": box_id,
                                "timeout_seconds": 30,
                                "idempotency_key": f"pr333-a9-inspect-stop-{box_id[:8]}-{STAMP}",
                                "work_ref": "pr333-a9",
                            },
                        ),
                    }
                )
            after = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
            after_box = after.get("box") or {}
            record["after_state"] = after_box.get("native_state")
            record["after_autostart"] = (after_box.get("native_options") or {}).get("boot.autostart")
            record["after_peers"] = ((after.get("sections") or {}).get("peers") or {}).get("data")
            record["after_forwards"] = ((after.get("sections") or {}).get("forwards") or {}).get("data")
    print(json.dumps(out, indent=2, sort_keys=True, default=str))
    print("PR333_A9_ORDINARY_INSPECT=RECORDED")


if __name__ == "__main__":
    main()
