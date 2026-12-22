#!/usr/bin/env python3
"""PR #333 A9 restop of the retained TCP Forward after comparison.

Stops the compared TCP fixture so port occupation can run against the
retained Host port. Does not delete the original Forward.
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
STAMP = "20261221944drestop"


def listener_present(port: int) -> bool:
    rows = subprocess.check_output(["ss", "-H", "-ltn", f"sport = :{port}"], text=True)
    return bool(rows.strip())


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_loopback_restop.py --exact-installed-lab")
    inv = json.loads(INVENTORY.read_text())
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        reply = client.call(
            "box_stop",
            {
                "box_id": inv["box_id"],
                "timeout_seconds": 60,
                "idempotency_key": f"pr333-a9-fwd-restop-{STAMP}",
                "work_ref": "pr333-a9-fwd",
            },
        ).structured
        done = client.poll_operation(reply["operation_id"], seconds=240)
        print("box_stop", done["operation_id"], done["state"], flush=True)
        if done["state"] != "SUCCEEDED":
            raise SystemExit(f"restop original {done['operation_id']} state={done['state']}")
        box = client.call("box_get", {"box_id": inv["box_id"]}).structured.get("box") or {}
        state = str(box.get("native_state") or box.get("state") or "")
        if state.lower() != "stopped":
            raise SystemExit(f"Box not stopped: {state}")
        if listener_present(int(inv["listen"])):
            raise SystemExit("Host listener still present after restop")
        forwards = client.call("endpoint_forward_list", {"box_id": inv["box_id"]}).structured.get("forwards") or []
        if len(forwards) != 1 or forwards[0].get("forward_id") != inv["forward_id"] or forwards[0].get("state") != "CONFIRMED":
            raise SystemExit(f"Forward identity changed after restop: {forwards!r}")
        print(
            f"PR333_A9_LOOPBACK_RESTOP=PASS stop={done['operation_id']} forward={inv['forward_id']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
