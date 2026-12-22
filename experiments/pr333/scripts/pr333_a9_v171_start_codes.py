#!/usr/bin/env python3
"""Capture sanitized v1.7.1 start refusal while a confirmed grant remains.

Does not revoke the grant, stop Boxes, or call Incus start.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
SRC_ID = "cfc1e9cb-1406-4234-92c7-59c3770a3461"
DST_ID = "985e8924-9bea-4c8e-b5bc-2e68801fcd47"
CONTROL_ID = "08bdc26a-e844-4379-9e79-c8470c6b62c3"


def raw(client: LoopbackMCP, name: str, args: dict) -> dict:
    reply = client._request("tools/call", {"name": name, "arguments": args})
    result = reply.get("result") or {}
    structured = result.get("structuredContent") or {}
    print(
        "A9S_RAW",
        name,
        json.dumps(
            {
                "isError": result.get("isError"),
                "code": structured.get("code") or structured.get("error_class"),
                "category": structured.get("category"),
                "admission": structured.get("admission"),
                "message": structured.get("message"),
                "keys": sorted(structured),
            },
            sort_keys=True,
            default=str,
        ),
        flush=True,
    )
    return structured


def snapshot(client: LoopbackMCP, box_id: str) -> dict:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
    box = got.get("box") or got
    sections = got.get("sections") or {}
    row = {
        "box_id": box.get("box_id") or box_id,
        "name": box.get("name"),
        "native_state": box.get("native_state"),
        "autostart": (box.get("native_options") or {}).get("boot.autostart"),
        "peers": (sections.get("peers") or {}).get("data"),
        "forwards": (sections.get("forwards") or {}).get("data"),
    }
    print("A9S_SNAP", json.dumps(row, sort_keys=True, default=str), flush=True)
    return row


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_v171_start_codes.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9S_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("version") != "1.7.1":
        raise SystemExit("start-code helper requires installed v1.7.1")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        before_src = snapshot(client, SRC_ID)
        before_dst = snapshot(client, DST_ID)
        before_ctl = snapshot(client, CONTROL_ID)
        raw(
            client,
            "box_start",
            {
                "box_id": SRC_ID,
                "idempotency_key": "pr333-a9s-start-peer-src-20261220h",
                "work_ref": "pr333-a9s",
            },
        )
        raw(
            client,
            "box_start",
            {
                "box_id": CONTROL_ID,
                "idempotency_key": "pr333-a9s-start-control-20261220h",
                "work_ref": "pr333-a9s",
            },
        )
        after_src = snapshot(client, SRC_ID)
        after_dst = snapshot(client, DST_ID)
        after_ctl = snapshot(client, CONTROL_ID)
        print("PR333_A9_V171_START_CODES=CAPTURED", flush=True)
        if after_src.get("native_state") != before_src.get("native_state"):
            print("A9S_SRC_STATE_CHANGED", flush=True)
        if after_ctl.get("native_state") != before_ctl.get("native_state"):
            print("A9S_CONTROL_STATE_CHANGED", flush=True)
        del before_dst, after_dst


if __name__ == "__main__":
    main()
