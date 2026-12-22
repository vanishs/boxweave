#!/usr/bin/env python3
"""Plan the same v1.7.1 to d1f5 hop twice, changing only the protected list.

Read-only plans. Does not apply. Binds to /root/pr333/candidate.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

CAND = Path("/root/pr333/candidate")
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
POLICY_CHANGED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64,192.0.2.0/24"


def field(text: str, name: str) -> str:
    prefix = name + "="
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.split("=", 1)[1].strip()
    return ""


def plan(protected: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            str(CAND / "install.sh"),
            "--upgrade",
            "--plan",
            "--lan-uplink",
            "eth0",
            "--lan-protected",
            protected,
            "--local-binary",
            str(CAND / "boxweave"),
            "--sha256",
            EXPECT,
        ],
        text=True,
        capture_output=True,
    )


def live_index(name: str) -> dict:
    out = subprocess.check_output(["ip", "-j", "link", "show", "dev", name], text=True)
    row = json.loads(out)[0]
    return {"name": row.get("ifname"), "index": row.get("ifindex"), "mac": row.get("address")}


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-v171-lab"]:
        raise SystemExit("usage: pr333_d1f5_a9_v171_digest_plans.py --exact-empty-v171-lab")
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    print("INSTALLED", info, flush=True)
    if '"version":"1.7.1"' not in info:
        raise SystemExit("lab is not v1.7.1")
    digest = hashlib.sha256((CAND / "boxweave").read_bytes()).hexdigest()
    print("CANDIDATE", digest, flush=True)
    if digest != EXPECT:
        raise SystemExit("candidate digest mismatch")
    print("LIVE_UPLINK", live_index("eth0"), flush=True)
    print("LIVE_BRIDGE", live_index("incusbr-1001"), flush=True)
    same = plan(PROTECTED)
    print("SAME_PLAN_RC", same.returncode, flush=True)
    print(same.stdout, same.stderr, flush=True)
    changed = plan(POLICY_CHANGED)
    print("POLICY_PLAN_RC", changed.returncode, flush=True)
    print(changed.stdout, changed.stderr, flush=True)
    same_lan = field(same.stdout, "lan_review_sha256")
    policy_lan = field(changed.stdout, "lan_review_sha256")
    print("SAME_LAN", same_lan, flush=True)
    print("POLICY_LAN", policy_lan, flush=True)
    print("POLICY_DIGEST_CHANGED", same_lan != policy_lan and bool(same_lan) and bool(policy_lan), flush=True)
    print("PR333_A9_V171_DIGEST_PLANS=OBSERVED", flush=True)


if __name__ == "__main__":
    main()
