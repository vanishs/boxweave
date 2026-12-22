#!/usr/bin/env python3
import json
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt

token = token_from_receipt(Path("/root/pr333/a9.receipt"))
with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
    tools = client.all_tools()
    for name in ("endpoint_forward_delete", "port_forward_delete", "endpoint_forward_list", "port_forward_list"):
        spec = tools.get(name)
        if spec:
            print("TOOL", name, json.dumps(spec.get("inputSchema"), sort_keys=True), flush=True)
    boxes = client.call("box_list", {"limit": 50}).structured
    fwd_box = next(b for b in boxes["boxes"] if b["name"] == "pr333-a9-on")
    print("BOX", json.dumps({k: fwd_box.get(k) for k in ("name", "box_id", "native_state")}, sort_keys=True), flush=True)
    for include in (["forwards"],):
        try:
            got = client.call("box_get", {"box_id": fwd_box["box_id"], "include": include}).structured
            print("BOX_GET", json.dumps(got, sort_keys=True, default=str), flush=True)
        except Exception as exc:
            print("BOX_GET_ERR", type(exc).__name__, getattr(exc, "diagnostic", str(exc)), flush=True)
    for name in ("endpoint_forward_list", "port_forward_list"):
        if name in tools:
            try:
                listed = client.call(name, {"box_id": fwd_box["box_id"]}).structured
                print("LIST", name, json.dumps(listed, sort_keys=True, default=str), flush=True)
            except MCPToolError as exc:
                print("LIST_ERR", name, json.dumps(exc.diagnostic, sort_keys=True), flush=True)
    try:
        client.call(
            "endpoint_forward_delete",
            {
                "box_id": fwd_box["box_id"],
                "forward_id": "missing",
                "idempotency_key": "pr333-bb2f-a9r-fwd-delete-diag-20261221c",
                "work_ref": "pr333-bb2f",
            },
        )
    except MCPToolError as exc:
        print("DELETE_DIAG", json.dumps(exc.diagnostic, sort_keys=True), flush=True)
