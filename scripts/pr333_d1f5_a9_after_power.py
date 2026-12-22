#!/usr/bin/env python3
"""Read LAN digest and live indexes after a nested lab reboot.

Does not change policy, AppArmor, or the outer host.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"


def live_link(name: str) -> dict:
    out = subprocess.check_output(["ip", "-j", "link", "show", "dev", name], text=True)
    row = json.loads(out)[0]
    return {"name": row.get("ifname"), "index": row.get("ifindex"), "mac": row.get("address")}


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-d1f5-lab"]:
        raise SystemExit("usage: pr333_d1f5_a9_after_power.py --exact-d1f5-lab")
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    print("INSTALLED", info, flush=True)
    binary = hashlib.sha256(Path("/usr/local/bin/boxweave").read_bytes()).hexdigest()
    print("BINARY", binary, flush=True)
    rec = json.loads(RECORD.read_text())
    print("RECORD", json.dumps(rec, sort_keys=True), flush=True)
    boundary = rec["Boundary"]
    uplink = boundary["Uplinks"][0]
    owner = boundary["Owner"]
    print("LIVE_UPLINK", live_link(uplink["Name"]), flush=True)
    print("LIVE_BRIDGE", live_link(owner["Name"]), flush=True)
    print("DIGEST", rec.get("Digest"), flush=True)
    print("PROTECTED", boundary.get("Protected"), flush=True)
    print("UPLINK_MAC", rec.get("UplinkMAC"), flush=True)
    doctor = subprocess.run(
        ["/usr/local/bin/boxweave", "doctor"],
        text=True,
        capture_output=True,
    )
    print("DOCTOR_RC", doctor.returncode, flush=True)
    print(doctor.stdout, doctor.stderr, flush=True)
    print("PR333_A9_AFTER_POWER=OBSERVED", flush=True)


if __name__ == "__main__":
    main()
