#!/usr/bin/env python3
"""Delete the stopped 1c7f3774 power-recheck fixture so the lab can be reused empty."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/power.receipt")
NAME = "pr333-1c7f-pwr"
BOX_ID = "beb3d219-c020-4bd7-8946-d1065ca798cc"
STAMP = "202612211c7fclean"


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_power_cleanup.py --exact-installed-lab")
    status = subprocess.check_output(
        ["incus", "--project", "user-1001", "info", NAME],
        text=True,
    )
    if "Status: Stopped" not in status and "Status: STOPPED" not in status:
        raise SystemExit("power fixture is not stopped")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        reply = client.call(
            "box_delete",
            {"box_id": BOX_ID, "idempotency_key": f"pr333-1c7f-pwr-delete-{STAMP}", "work_ref": "pr333-1c7f-pwr"},
        ).structured
        done = client.poll_operation(reply["operation_id"], seconds=240)
        print("box_delete", done["operation_id"], done["state"], flush=True)
        if done["state"] != "SUCCEEDED":
            raise SystemExit(f"delete original {done['operation_id']} state={done['state']}")
    leftover = subprocess.check_output(
        ["incus", "--project", "user-1001", "list", "--format", "csv", "-c", "n"],
        text=True,
    ).strip()
    if leftover:
        raise SystemExit(f"project not empty after cleanup: {leftover!r}")
    print("PR333_1C7F_POWER_CLEANUP=PASS", flush=True)


if __name__ == "__main__":
    main()
