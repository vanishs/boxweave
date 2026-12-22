#!/usr/bin/env python3
"""PR #333 A6 VLAN prevention evidence without repeating a forbidden inject.

Reads the original VLAN retry observation, local and expanded NIC, and
installed rules. Does not set VLAN, change project policy, or mutate NICs.
"""
from __future__ import annotations

import os
import subprocess
import sys

PROJECT = "user-1001"
PROBE = "pr333-a6v"


def incus(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["incus", "--project", PROJECT, *args],
        check=False,
        text=True,
        capture_output=True,
    )


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a6_vlan_evidence.py --exact-installed-lab")
    listed = incus("list", PROBE, "--format", "csv", "-c", "ns")
    print("A6_PROBE_LIST", listed.returncode, listed.stdout.strip(), flush=True)
    if listed.returncode != 0 or not listed.stdout.startswith(PROBE + ","):
        print("PR333_A6_VLAN=OPEN probe_absent", flush=True)
        return
    local = incus("config", "device", "get", PROBE, "eth0", "vlan")
    print("A6_LOCAL_VLAN", local.returncode, (local.stdout or "").strip() or "UNSET", flush=True)
    show = incus("config", "show", PROBE, "--expanded")
    vlan_lines = [ln for ln in (show.stdout or "").splitlines() if "vlan" in ln.lower()]
    print("A6_EXPANDED_VLAN_LINES", vlan_lines or ["NONE"], flush=True)
    nic = incus("config", "device", "show", PROBE)
    print("A6_DEVICE_SHOW")
    sys.stdout.write(nic.stdout)
    nft = subprocess.run(["nft", "list", "tables"], check=False, text=True, capture_output=True)
    print("A6_NFT_TABLES")
    sys.stdout.write(nft.stdout)
    if (local.stdout or "").strip():
        raise SystemExit("VLAN is set; unexpected after project prevention")
    print("PR333_A6_VLAN=BLOCKED project_forbids_vlan_inject evidence_only", flush=True)


if __name__ == "__main__":
    main()
