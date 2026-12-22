#!/usr/bin/env python3
"""Capture sanitized v1.7.1 start refusal while a confirmed grant remains.

Reads MCP error metadata. Does not revoke the grant or call Incus start.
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
CONTROL_ID = "08bdc26a-e844-4379-9e79-c8470c6b62c3"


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
                parsed = {"text": text[:400]}
            if isinstance(parsed, dict):
                return {
                    "code": parsed.get("code"),
                    "category": parsed.get("category"),
                    "admission": parsed.get("admission"),
                    "message": parsed.get("message") or parsed.get("text"),
                }
    return {"keys": sorted(result) if isinstance(result, dict) else []}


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


def probe_start(client: LoopbackMCP, box_id: str, key: str) -> dict:
    result = client._request(
        "tools/call",
        {
            "name": "box_start",
            "arguments": {"box_id": box_id, "idempotency_key": key, "work_ref": "pr333-a9s2"},
        },
    )
    rec = {
        "box_id": box_id,
        "isError": result.get("isError"),
        "error": error_body(result) if result.get("isError") is True else None,
        "operation_id": (result.get("structuredContent") or {}).get("operation_id"),
        "state": (result.get("structuredContent") or {}).get("state"),
    }
    print("A9S_START", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_v171_start_codes_r2.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9S_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("version") != "1.7.1":
        raise SystemExit("start-code helper requires installed v1.7.1")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        status = client.host_status()
        print(
            "A9S_HOST",
            json.dumps(
                {
                    "ready": status.get("ready"),
                    "mcp_ready": status.get("mcp_ready"),
                    "version": status.get("version"),
                    "commit": status.get("commit"),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        snapshot(client, SRC_ID)
        snapshot(client, CONTROL_ID)
        probe_start(client, SRC_ID, "pr333-a9s2-start-peer-src-20261220")
        probe_start(client, CONTROL_ID, "pr333-a9s2-start-control-20261220")
        snapshot(client, SRC_ID)
        snapshot(client, CONTROL_ID)
        print("PR333_A9_V171_START_CODES=CAPTURED", flush=True)


if __name__ == "__main__":
    main()
