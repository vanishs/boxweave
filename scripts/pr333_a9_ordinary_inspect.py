#!/usr/bin/env python3
"""Capture sanitized ordinary-maintenance evidence on an installed lab.

Records Box IDs, native state, autostart, grant and Forward inventory, and
one stop/update refusal diagnostic. Does not stop Boxes, revoke grants, or
print credentials.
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


def slim(box: dict) -> dict:
    keep = (
        "box_id",
        "name",
        "native_state",
        "state",
        "internet",
        "peers",
        "forwards",
        "autostart",
        "native_options",
    )
    return {k: box.get(k) for k in keep if k in box}


def refusal(client: LoopbackMCP, name: str, args: dict) -> dict:
    try:
        reply = client.call(name, args).structured
        return {"tool": name, "admitted": True, "reply_keys": sorted(reply)}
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
        }


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] not in (["--exact-installed-lab"], ["--exact-installed-lab", "--probe-refusals"]):
        raise SystemExit("usage: pr333_a9_ordinary_inspect.py --exact-installed-lab [--probe-refusals]")
    probe = sys.argv[1:] == ["--exact-installed-lab", "--probe-refusals"]
    token = token_from_receipt(RECEIPT)
    out: dict = {"boxes": [], "refusals": []}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        for box in listed_boxes(client):
            box_id = box["box_id"]
            detail = client.call("box_get", {"box_id": box_id}).structured
            record = slim(detail.get("box") or detail)
            record["box_id"] = box_id
            record["name"] = box.get("name")
            record["detail_keys"] = sorted(detail)
            out["boxes"].append(record)
            if probe:
                out["refusals"].append(
                    refusal(
                        client,
                        "box_update",
                        {
                            "box_id": box_id,
                            "autostart": False,
                            "idempotency_key": f"pr333-a9-inspect-autostart-{box_id[:8]}-20261220b",
                            "work_ref": "pr333-a9",
                        },
                    )
                )
                out["refusals"].append(
                    refusal(
                        client,
                        "box_stop",
                        {
                            "box_id": box_id,
                            "idempotency_key": f"pr333-a9-inspect-stop-{box_id[:8]}-20261220b",
                            "work_ref": "pr333-a9",
                        },
                    )
                )
    print(json.dumps(out, indent=2, sort_keys=True))
    print("PR333_A9_ORDINARY_INSPECT=RECORDED")


if __name__ == "__main__":
    main()
