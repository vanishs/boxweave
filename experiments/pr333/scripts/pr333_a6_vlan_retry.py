#!/usr/bin/env python3
"""PR #333 A6 VLAN inject retry on the current candidate.

Creates a stopped disposable probe, attempts to set vlan=10 on eth0, and
records the native refusal. If the set succeeds, Start must refuse the
drifted identity and the VLAN is unset afterwards. Does not treat a
project-policy refusal as a product Start refusal.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import RECEIPT, listed_boxes, op  # noqa: E402
from pr333_a12_timing import IMAGE  # noqa: E402

PROJECT = "user-1001"
PROBE = "pr333-a6v"
STAMP = "20261221v"


def incus(*args: str) -> str:
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a6_vlan_retry.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        existing = listed_boxes(client).get(PROBE)
        if existing:
            box_id = existing["box_id"]
            print(f"A6V_REUSE {PROBE} {box_id}", flush=True)
        else:
            created = op(
                client,
                "box_create",
                {
                    "name": PROBE,
                    "cpu": 1,
                    "memory_mib": 512,
                    "disk_gib": 4,
                    "image": IMAGE,
                    "internet": False,
                    "start": False,
                },
                f"pr333-a6v-create-{STAMP}",
            )
            box_id = created.get("box_uuid") or created.get("box_id")
            if not box_id:
                raise SystemExit("create missing box id")
        current = listed_boxes(client)[PROBE]
        state = str(current.get("native_state") or current.get("state") or "").lower()
        if state == "running":
            op(client, "box_stop", {"box_id": box_id}, f"pr333-a6v-stop-{STAMP}")
        before = incus("config", "device", "get", PROBE, "eth0", "vlan").strip()
        print("A6_ORIGINAL_VLAN", before or "UNSET", flush=True)
        vlan = subprocess.run(
            ["incus", "--project", PROJECT, "config", "device", "set", PROBE, "eth0", "vlan=10"],
            check=False,
            text=True,
            capture_output=True,
        )
        print("A6_VLAN_SET", vlan.returncode, (vlan.stderr or vlan.stdout).strip(), flush=True)
        if vlan.returncode != 0:
            after = incus("config", "device", "get", PROBE, "eth0", "vlan").strip()
            print("A6_AFTER_VLAN", after or "UNSET", flush=True)
            if after:
                raise SystemExit("VLAN remained set after refused inject")
            print("PR333_A6_VLAN=BLOCKED project_forbids_vlan_inject", flush=True)
            return
        try:
            client.call(
                "box_start",
                {
                    "box_id": box_id,
                    "idempotency_key": f"pr333-a6v-start-vlan-{STAMP}",
                    "work_ref": "pr333-a6",
                },
            )
            raise SystemExit("Start succeeded after VLAN drift")
        except MCPToolError as err:
            print("A6_START_VLAN", str(err)[:240], flush=True)
        subprocess.check_call(
            ["incus", "--project", PROJECT, "config", "device", "unset", PROBE, "eth0", "vlan"]
        )
        print("PR333_A6_VLAN=PASS start_refused_after_inject", flush=True)


if __name__ == "__main__":
    main()
