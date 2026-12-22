#!/usr/bin/env python3
"""Capture candidate HEAD ordinary Forward refusal codes and live claims.

Read-only on grants and Forwards. Replays autostart-off and stop only when
a live Forward claim is present, using fresh keys. Does not revoke, stop
via Incus, or print tokens.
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
STAMP = "20261220k"
CASES = {
    "forward": ["pr333-a9h-fwd"],
    "combined": ["pr333-a9h-comb-src", "pr333-a9h-comb-dst"],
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


def raw_call(client: LoopbackMCP, name: str, args: dict) -> dict:
    result = client._request("tools/call", {"name": name, "arguments": args})
    body = ((result.get("_meta") or {}).get("io.boxweave.error") or {})
    content = result.get("content") or []
    text = ""
    if content and isinstance(content[0], dict):
        text = str(content[0].get("text") or "")[:240]
    return {
        "tool": name,
        "is_error": result.get("isError") is True,
        "code": body.get("code"),
        "category": body.get("category"),
        "admission": body.get("admission"),
        "message": (body.get("message") or text)[:240],
    }


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_head_ordinary_codes.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    out: dict = {"cases": {}}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        for case, names in CASES.items():
            rows = []
            for name in names:
                box = boxes[name]
                box_id = box["box_id"]
                detail = client.call(
                    "box_get", {"box_id": box_id, "include": ["peers", "forwards"]}
                ).structured
                current = detail.get("box") or {}
                sections = detail.get("sections") or {}
                rows.append(
                    {
                        "name": name,
                        "box_id": box_id,
                        "native_state": current.get("native_state"),
                        "autostart": (current.get("native_options") or {}).get(
                            "boot.autostart"
                        ),
                        "peers": (sections.get("peers") or {}).get("data"),
                        "forwards": (sections.get("forwards") or {}).get("data"),
                        "update": raw_call(
                            client,
                            "box_update",
                            {
                                "box_id": box_id,
                                "boot.autostart": False,
                                "idempotency_key": f"pr333-a9h-code-autostart-{box_id[:8]}-{STAMP}",
                                "work_ref": "pr333-a9",
                            },
                        ),
                        "stop": raw_call(
                            client,
                            "box_stop",
                            {
                                "box_id": box_id,
                                "timeout_seconds": 30,
                                "idempotency_key": f"pr333-a9h-code-stop-{box_id[:8]}-{STAMP}",
                                "work_ref": "pr333-a9",
                            },
                        ),
                    }
                )
                after = client.call("box_get", {"box_id": box_id}).structured
                after_box = after.get("box") or {}
                rows[-1]["after_state"] = after_box.get("native_state")
                rows[-1]["after_autostart"] = (after_box.get("native_options") or {}).get(
                    "boot.autostart"
                )
            out["cases"][case] = rows
    print(json.dumps(out, indent=2, sort_keys=True, default=str))
    print("PR333_A9_HEAD_ORDINARY_CODES=RECORDED")


if __name__ == "__main__":
    main()
