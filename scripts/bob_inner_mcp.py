#!/usr/bin/env python3
"""Run a bounded inner loopback MCP call from a private token receipt.

The token is consumed in-process and is never printed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from mcp_operation import observe
from mcp_testkit import LoopbackMCP, MCPError, token_from_receipt, token_receipt_id


def receipt_path(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute receipt path required")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-installed-lab", action="store_true", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--url", default="http://127.0.0.1:18650/mcp")
    parser.add_argument("--timeout", type=float, default=12.0)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("host-status")
    sub.add_parser("inspect")
    op = sub.add_parser("operation")
    op.add_argument("operation_id")
    op.add_argument("--wait-seconds", type=float, default=30)
    op.add_argument("--exec-output", action="store_true")
    op.add_argument("--keep-output", action="store_true")
    op.add_argument("--expected-exit", type=int, default=0)
    op.add_argument("--max-stream-bytes", type=int, default=1024 * 1024)
    args = parser.parse_args(argv)
    try:
        receipt = receipt_path(args.receipt)
        token_id = token_receipt_id(receipt)
        token = token_from_receipt(receipt)
        with LoopbackMCP(args.url, token=token, timeout=args.timeout,
                         allow_mutations=False) as mcp:
            if args.action == "host-status":
                result = {"scope": "INNER_MCP", "token_id": token_id,
                          "host_status": mcp.host_status()}
            elif args.action == "inspect":
                tools = mcp.all_tools()
                result = {"scope": "INNER_MCP", "token_id": token_id,
                          "tool_count": len(tools), "names": sorted(tools)}
            else:
                result = observe(mcp, args.operation_id, seconds=args.wait_seconds,
                                 exec_output=args.exec_output, expected_exit=args.expected_exit,
                                 max_stream_bytes=args.max_stream_bytes,
                                 keep_output=args.keep_output)
                result["token_id"] = token_id
                result["scope"] = "INNER_MCP"
        dumped = json.dumps(result, indent=2, sort_keys=True)
        if token in dumped:
            raise ValueError("refusing to print a token")
        print(dumped)
        if args.action == "operation":
            return 0 if result["verdict"] in ("OPERATION_SUCCEEDED", "EXEC_VERIFIED") else 1
        return 0
    except (MCPError, OSError, ValueError, TypeError, KeyError) as exc:
        message = str(exc)
        print("ERROR: inner MCP observation failed", file=sys.stderr)
        if "token" not in message.lower():
            print(message, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
