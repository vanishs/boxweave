#!/usr/bin/env python3
"""Record the original A9 Forward ordinary-stop refusal code.

Replays the same original stop key used by pr333_a9_retain_forward.py.
Does not mint a new stop key, delete the Forward, force Incus power, or
edit SQLite. Leaves the live Forward fixture Running for review.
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
NAME = "pr333-a9f"
BOX_ID = "2070ae44-ebaa-41f5-98ca-9aad0e45a377"
FORWARD_ID = "ebbb4b2b0610b5a71acb729844bdb8f1"
STOP_KEY = "pr333-a9f-stop-20261221f"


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


def raw_call(client: LoopbackMCP, name: str, args: dict) -> dict:
    result = client._request("tools/call", {"name": name, "arguments": args})
    body = (result.get("_meta") or {}).get("io.boxweave.error") or {}
    content = result.get("content") or []
    text = ""
    if content and isinstance(content[0], dict):
        text = str(content[0].get("text") or "")[:240]
    rec = {
        "tool": name,
        "is_error": result.get("isError") is True,
        "code": body.get("code"),
        "category": body.get("category"),
        "admission": body.get("admission"),
        "message": (body.get("message") or text)[:240],
        "operation_id": (result.get("structuredContent") or {}).get("operation_id"),
    }
    print("A9F_RAW", json.dumps(rec, sort_keys=True), flush=True)
    return rec


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_retain_forward_code.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        box = listed_boxes(client).get(NAME)
        if not box or box.get("box_id") != BOX_ID:
            raise SystemExit(f"fixture identity changed: {box}")
        before_state = str(box.get("native_state") or box.get("state") or "")
        print(f"A9F_BEFORE state={before_state} uuid={box.get('box_id')}", flush=True)
        detail = client.call("box_get", {"box_id": BOX_ID, "include": ["peers", "forwards"]}).structured
        print("A9F_GET", json.dumps(detail, sort_keys=True, default=str)[:2000], flush=True)
        fwd = client.call("endpoint_forward_list", {}).structured
        print("A9F_FORWARDS", json.dumps(fwd, sort_keys=True, default=str)[:2000], flush=True)
        forwards = fwd.get("forwards") or []
        live = [row for row in forwards if row.get("forward_id") == FORWARD_ID]
        if len(live) != 1 or live[0].get("state") != "CONFIRMED":
            raise SystemExit(f"live Forward fixture missing: {fwd}")
        rec = raw_call(
            client,
            "box_stop",
            {
                "box_id": BOX_ID,
                "timeout_seconds": 30,
                "idempotency_key": STOP_KEY,
                "work_ref": "pr333-a9f",
            },
        )
        after = listed_boxes(client)[NAME]
        native = str(after.get("native_state") or after.get("state") or "")
        print(f"A9F_AFTER state={native} uuid={after.get('box_id')}", flush=True)
        if after.get("box_id") != BOX_ID:
            raise SystemExit("fixture UUID changed")
        if rec.get("is_error") is True and native.lower() == "running":
            print(
                "PR333_A9_RETAIN_FORWARD=BLOCKED "
                f"code={rec.get('code')} admission={rec.get('admission')} "
                "live_forward_fences_ordinary_stop",
                flush=True,
            )
            return
        raise SystemExit(f"unexpected Forward stop outcome {rec} state={native}")


if __name__ == "__main__":
    main()
