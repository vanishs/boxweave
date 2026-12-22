#!/usr/bin/env python3
import json
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt

token = token_from_receipt(Path("/root/pr333/a9.receipt"))
with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
    boxes = client.call("box_list", {"limit": 50}).structured
    src = next(b for b in boxes["boxes"] if b["name"] == "pr333-a9-grant-src")
    print("BOX", json.dumps(src, sort_keys=True, default=str), flush=True)
    try:
        reply = client.call(
            "box_start",
            {
                "box_id": src["box_id"],
                "idempotency_key": "pr333-bb2f-a9r-diag-start-src-20261221b",
                "work_ref": "pr333-bb2f",
            },
        )
        print("START", json.dumps(reply.structured, sort_keys=True, default=str), flush=True)
    except MCPToolError as exc:
        print("DIAG", json.dumps(exc.diagnostic, sort_keys=True, default=str), flush=True)
        print("ERR", str(exc), flush=True)
        raise SystemExit(1)
    except Exception as exc:
        print("OTHER", type(exc).__name__, str(exc), flush=True)
        raise
