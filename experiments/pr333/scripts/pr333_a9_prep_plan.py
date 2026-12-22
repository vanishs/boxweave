#!/usr/bin/env python3
"""PR #333 A9 read-only populated conversion plan.

Prints the original upgrade/downgrade plan refusal without applying.
Does not stop Boxes, revoke grants, or edit the ledger. CASE is
stopped, running, peer, forward or combined. Peer/forward/combined
require the named Boxes already running with the live claims.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

CASES = {
    "stopped": (),
    "running": ("pr333-a9m-control",),
    "peer": ("pr333-a9m-peer-src", "pr333-a9m-peer-dst"),
    "forward": ("pr333-a9m-fwd",),
    "combined": ("pr333-a9m-comb-src", "pr333-a9m-comb-dst"),
}
PROJECT = "user-1001"
CAND = Path("/root/pr333/candidate-e373")
REL = Path("/root/pr333/v171/boxweave-v1.7.1-linux-amd64")
V171_SHA = "5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f"


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, check=False)


def inventory() -> dict:
    listed = run(["incus", "list", "--project", PROJECT, "--format", "json"])
    if listed.returncode != 0:
        raise SystemExit(listed.stderr)
    boxes = []
    for item in json.loads(listed.stdout):
        boxes.append(
            {
                "name": item.get("name"),
                "status": item.get("status"),
                "uuid": (item.get("config") or {}).get("volatile.uuid"),
                "autostart": (item.get("config") or {}).get("boot.autostart"),
            }
        )
    return {"boxes": boxes}


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-populated-lan-lab":
        raise SystemExit("usage: pr333_a9_prep_plan.py --exact-populated-lan-lab CASE")
    case = sys.argv[2]
    if case not in CASES:
        raise SystemExit("CASE must be stopped, running, peer, forward or combined")
    info = run(["/usr/local/bin/boxweave", "build-info"])
    print("BUILD_INFO", info.stdout.strip(), flush=True)
    before = inventory()
    print("INVENTORY", json.dumps(before, sort_keys=True), flush=True)
    sha = run(["sha256sum", str(REL)]).stdout.split()[0]
    if sha != V171_SHA:
        raise SystemExit(f"v1.7.1 digest mismatch {sha}")
    plan = run(
        [
            str(CAND / "install.sh"),
            "--downgrade",
            "--plan",
            "--local-binary",
            str(REL),
            "--sha256",
            sha,
        ]
    )
    print("PLAN_RC", plan.returncode, flush=True)
    print("PLAN_STDOUT", plan.stdout, flush=True)
    print("PLAN_STDERR", plan.stderr, flush=True)
    after = inventory()
    print("INVENTORY_AFTER", json.dumps(after, sort_keys=True), flush=True)
    if before != after:
        raise SystemExit("plan mutated Box inventory")
    print(f"PR333_A9_PREP_PLAN=RECORDED case={case} rc={plan.returncode}", flush=True)


if __name__ == "__main__":
    main()
