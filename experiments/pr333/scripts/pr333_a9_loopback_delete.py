#!/usr/bin/env python3
"""PR #333 A9 delete of the compared retained loopback Forward.

Deletes the original TCP Forward only after five-checkpoint comparison.
Verifies the Host listener remains absent. Does not recreate the Forward.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
INVENTORY = Path("/root/pr333/a9-loopback.json")
STARTED = Path("/root/pr333/a9-ledger/started.json")
STAMP = "20261221944ddelete"


def listener_present(port: int) -> bool:
    rows = subprocess.check_output(["ss", "-H", "-ltn", f"sport = :{port}"], text=True)
    return bool(rows.strip())


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_loopback_delete.py --exact-installed-lab")
    if not STARTED.exists():
        raise SystemExit("comparison checkpoint started.json is missing")
    inv = json.loads(INVENTORY.read_text())
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        reply = client.call(
            "endpoint_forward_delete",
            {
                "forward_id": inv["forward_id"],
                "idempotency_key": f"pr333-a9-fwd-delete-{STAMP}",
                "work_ref": "pr333-a9-fwd",
            },
        ).structured
        done = client.poll_operation(reply["operation_id"], seconds=240)
        print("endpoint_forward_delete", done["operation_id"], done["state"], flush=True)
        if done["state"] != "SUCCEEDED":
            raise SystemExit(f"delete original {done['operation_id']} state={done['state']}")
        forwards = client.call("endpoint_forward_list", {"box_id": inv["box_id"]}).structured.get("forwards") or []
        remaining = [row for row in forwards if row.get("forward_id") == inv["forward_id"] and row.get("state") != "DELETED"]
        if remaining:
            raise SystemExit(f"original Forward still listed: {remaining!r}")
        if listener_present(int(inv["listen"])):
            raise SystemExit("Host listener still present after Forward delete")
        print(
            f"PR333_A9_LOOPBACK_DELETE=PASS delete={done['operation_id']} forward={inv['forward_id']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
