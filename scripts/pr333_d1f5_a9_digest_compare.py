#!/usr/bin/env python3
"""Compare installed LAN digest against live indexes and a policy-only plan.

Read-only except writing a private work directory. Does not apply upgrades,
change interfaces, or edit the LAN record.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")
CAND = Path("/root/pr333/candidate")
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
POLICY_CHANGED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64,192.0.2.0/24"


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True)


def live_link(name: str) -> dict:
    out = subprocess.check_output(["ip", "-j", "link", "show", "dev", name], text=True)
    rows = json.loads(out)
    row = rows[0]
    return {
        "name": row.get("ifname"),
        "index": row.get("ifindex"),
        "mac": row.get("address"),
        "group": None,
    }


def field(text: str, name: str) -> str:
    prefix = name + "="
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.split("=", 1)[1].strip()
    return ""


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-d1f5-lab":
        raise SystemExit("usage: pr333_d1f5_a9_digest_compare.py --exact-d1f5-lab WORKDIR")
    work = Path(sys.argv[2])
    if not work.is_absolute() or work.exists():
        raise SystemExit("fresh absolute work directory required")
    work.mkdir(mode=0o700)
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    print("INSTALLED", info, flush=True)
    binary = hashlib.sha256(Path("/usr/local/bin/boxweave").read_bytes()).hexdigest()
    print("BINARY", binary, flush=True)
    if binary != EXPECT:
        raise SystemExit("installed binary is not the pinned d1f5 candidate")
    rec = json.loads(RECORD.read_text())
    print("RECORD", json.dumps(rec, sort_keys=True), flush=True)
    (work / "lan-boundary.json").write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n")
    boundary = rec["Boundary"]
    uplink = boundary["Uplinks"][0]
    owner = boundary["Owner"]
    live_up = live_link(uplink["Name"])
    live_br = live_link(owner["Name"])
    print("LIVE_UPLINK", live_up, flush=True)
    print("LIVE_BRIDGE", live_br, flush=True)
    print("RECORDED_UPLINK", uplink, flush=True)
    print("RECORDED_BRIDGE", owner, flush=True)
    print("DIGEST", rec.get("Digest"), flush=True)
    print("PROTECTED", boundary.get("Protected"), flush=True)
    print("GATEWAYS", boundary.get("Gateway4"), boundary.get("Gateway6"), flush=True)
    print("UPLINK_MAC", rec.get("UplinkMAC"), flush=True)
    print("NATIVE_REVIEW", rec.get("NativeReview"), flush=True)
    index_match = live_up["index"] == uplink["Index"] and live_br["index"] == owner["Index"]
    mac_match = live_up["mac"] == rec.get("UplinkMAC")
    print("INDEX_MATCH", index_match, flush=True)
    print("MAC_MATCH", mac_match, flush=True)

    wrapper = CAND / "install.sh"
    same = run(
        [
            str(wrapper),
            "--upgrade",
            "--plan",
            "--lan-uplink",
            uplink["Name"],
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            "/usr/local/bin/boxweave",
            "--sha256",
            EXPECT,
        ]
    )
    print("SAME_PLAN_RC", same.returncode, flush=True)
    print(same.stdout, same.stderr, flush=True)
    changed = run(
        [
            str(wrapper),
            "--upgrade",
            "--plan",
            "--lan-uplink",
            uplink["Name"],
            "--lan-protected",
            POLICY_CHANGED,
            "--local-binary",
            "/usr/local/bin/boxweave",
            "--sha256",
            EXPECT,
        ]
    )
    print("POLICY_PLAN_RC", changed.returncode, flush=True)
    print(changed.stdout, changed.stderr, flush=True)
    print("SAME_LAN", field(same.stdout, "lan_review_sha256"), flush=True)
    print("POLICY_LAN", field(changed.stdout, "lan_review_sha256"), flush=True)
    print("PR333_A9_DIGEST_COMPARE=OBSERVED", flush=True)


if __name__ == "__main__":
    main()
