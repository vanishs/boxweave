#!/usr/bin/env python3
"""Record inner MCP refusal codes for stop/update on named Boxes.

Uses only advertised tools. Does not stop Boxes, revoke grants, or print
tokens. Writes /root/pr333/a9m-refusal-<CASE>.json.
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
CASES = {
    "peer": ("pr333-a9m-peer-src", "pr333-a9m-peer-dst"),
    "forward": ("pr333-a9m-fwd",),
    "combined": ("pr333-a9m-comb-src", "pr333-a9m-comb-dst"),
}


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


def error_body(result: dict) -> dict:
    meta = result.get("_meta") if isinstance(result, dict) else None
    body = meta.get("io.boxweave.error") if isinstance(meta, dict) else None
    if isinstance(body, dict):
        return {
            "code": body.get("code"),
            "category": body.get("category"),
            "admission": body.get("admission"),
            "message": body.get("message"),
        }
    content = result.get("content") if isinstance(result, dict) else None
    if isinstance(content, list) and content and isinstance(content[0], dict):
        text = content[0].get("text")
        if isinstance(text, str):
            try:
                parsed = json.loads(text)
            except ValueError:
                parsed = None
            if isinstance(parsed, dict):
                return {
                    "code": parsed.get("code"),
                    "category": parsed.get("category"),
                    "admission": parsed.get("admission"),
                    "message": parsed.get("message"),
                }
    return {}


def probe(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    result = client._request("tools/call", {"name": name, "arguments": dict(args, idempotency_key=key, work_ref="pr333-a9m")})
    if result.get("isError") is True:
        body = error_body(result)
        rec = {
            "tool": name,
            "admitted": False,
            "code": body.get("code"),
            "category": body.get("category"),
            "admission": body.get("admission"),
            "message": body.get("message"),
        }
        print("A9M_CODE", json.dumps(rec, sort_keys=True), flush=True)
        return rec
    reply = result.get("structuredContent") or {}
    op_id = reply.get("operation_id")
    rec = {"tool": name, "admitted": True, "operation_id": op_id, "reply_keys": sorted(reply)}
    if op_id:
        done = client.poll_operation(op_id, seconds=60)
        rec["state"] = done.get("state")
        rec["error_class"] = done.get("error_class")
    print("A9M_CODE", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a9_refusal_codes.py --exact-installed-lab CASE")
    case = sys.argv[2]
    if case not in CASES:
        raise SystemExit("CASE must be peer, forward or combined")
    token = token_from_receipt(RECEIPT)
    results = []
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        for name in CASES[case]:
            box = boxes.get(name)
            if not box:
                raise SystemExit(f"missing {name}")
            box_id = box["box_id"]
            results.append(probe(
                client, "box_update",
                {"box_id": box_id, "boot.autostart": False},
                f"pr333-a9m-code-{case}-autostart-off-{name}-20261220",
            ))
            results.append(probe(
                client, "box_stop",
                {"box_id": box_id, "timeout_seconds": 30},
                f"pr333-a9m-code-{case}-stop-{name}-20261220",
            ))
    Path(f"/root/pr333/a9m-refusal-{case}.json").write_text(
        json.dumps({"case": case, "results": results}, indent=2, sort_keys=True, default=str) + "\n"
    )
    print("PR333_A9_REFUSAL_CODES=RECORDED", flush=True)


if __name__ == "__main__":
    main()
