#!/usr/bin/env python3
"""Read-only inner activity evidence for one packet-lab Operation."""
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


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a9_inner_evidence.py --exact-installed-lab OPERATION_ID")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=False, timeout=60) as client:
        rec = client.call(
            "box_activity_get",
            {"view": "evidence", "operation_id": sys.argv[2]},
        ).structured
    print(json.dumps(rec, indent=2, sort_keys=True, default=str)[:12000])
    print("PR333_A9_INNER_EVIDENCE=RECORDED")


if __name__ == "__main__":
    main()
