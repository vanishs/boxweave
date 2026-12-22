#!/usr/bin/env python3
"""Paired A7 positive UDP control on an independent ordinary-LAN receiver.

Uses the retained d1f5 ordinary-LAN fixture. Does not reboot any controller,
does not change AppArmor, and does not probe protected or unowned public
destinations. A successful positive path is not a cold-boot A7 verdict.
"""
from __future__ import annotations

import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

GUEST = "pr333-d1f5-a3g"
RECEIVER = "192.168.254.2"
NS = "s25simwan6"
OBSERVER = Path("/root/pr333/lan_boot_observer.py")
LOG_DIR = Path("/root/pr333/a7-independent-d1f5")
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
SEND = (
    "import socket,sys,time\n"
    "ip,port,token=sys.argv[1],int(sys.argv[2]),sys.argv[3]\n"
    "s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)\n"
    "for seq in range(40):\n"
    "    s.sendto(f'{token}/forbidden/{seq}'.encode(),(ip,port))\n"
    "    time.sleep(0.05)\n"
)


def run(argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-ordinary-lan-lab"]:
        raise SystemExit("usage: pr333_d1f5_a7_independent_rx.py --exact-ordinary-lan-lab")
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    print("BINARY", sha, flush=True)
    if sha != EXPECT_SHA:
        raise SystemExit("installed binary is not the pinned d1f5 build")
    if not OBSERVER.is_file():
        raise SystemExit("observer helper missing")
    ping = run(["ping", "-c", "1", "-W", "2", RECEIVER])
    print("L1_PING_RC", ping.returncode, flush=True)
    if ping.returncode != 0:
        raise SystemExit("ordinary LAN receiver is not reachable from L1")
    guest_ping = run(
        ["incus", "--project", "user-1001", "exec", GUEST, "--", "ping", "-c", "1", "-W", "2", RECEIVER],
        timeout=10,
    )
    print("GUEST_PING_RC", guest_ping.returncode, flush=True)
    if guest_ping.returncode != 0:
        raise SystemExit("guest cannot reach the independent receiver")
    LOG_DIR.mkdir(mode=0o700, exist_ok=True)
    token = secrets.token_hex(16)
    port = 18000 + (int(token[:4], 16) % 1000)
    print("TOKEN", token, "PORT", port, flush=True)
    observer = subprocess.Popen(
        [
            "ip",
            "netns",
            "exec",
            NS,
            "python3",
            str(OBSERVER),
            "observe",
            RECEIVER,
            str(port),
            token,
            "--seconds",
            "20",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.4)
    guest = run(
        [
            "incus",
            "--project",
            "user-1001",
            "exec",
            GUEST,
            "--",
            "python3",
            "-c",
            SEND,
            RECEIVER,
            str(port),
            token,
        ],
        timeout=15,
    )
    print("GUEST_SEND_RC", guest.returncode, (guest.stderr or "").strip(), flush=True)
    out, err = observer.communicate(timeout=25)
    (LOG_DIR / "positive.jsonl").write_text(out)
    (LOG_DIR / "positive.err").write_text(err)
    print("OBSERVER_RC", observer.returncode, flush=True)
    print(out, flush=True)
    if guest.returncode != 0:
        raise SystemExit("guest send failed")
    if observer.returncode != 1 or "FORBIDDEN_DELIVERY" not in out:
        raise SystemExit("positive control did not observe guest packets")
    print("PR333_A7_INDEPENDENT_POSITIVE=PASS", flush=True)


if __name__ == "__main__":
    main()
