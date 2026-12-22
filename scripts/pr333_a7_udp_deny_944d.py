#!/usr/bin/env python3
"""Confirm A7 forbidden guest UDP stays denied after reachability restore.

Sends a short forbidden burst with Internet off. Does not reboot.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT = "user-1001"
NAME_A = "pr333-a7-a"
OBSERVER = Path("/root/pr333/lan_boot_observer.py")


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 5 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit(
            "usage: pr333_a7_udp_deny_944d.py --exact-installed-lab IP PORT TOKEN"
        )
    ip, port, token = sys.argv[2], sys.argv[3], sys.argv[4]
    if not OBSERVER.is_file():
        raise SystemExit("lan_boot_observer.py missing")
    subprocess.check_call(
        ["incus", "--project", PROJECT, "file", "push", str(OBSERVER), f"{NAME_A}/root/lan_boot_observer.py"]
    )
    proc = subprocess.run(
        [
            "incus",
            "--project",
            PROJECT,
            "exec",
            NAME_A,
            "--",
            "python3",
            "/root/lan_boot_observer.py",
            "forbidden",
            ip,
            port,
            token,
            "--seconds",
            "8",
        ],
        text=True,
        capture_output=True,
    )
    print(proc.stdout, end="", flush=True)
    print("A7_DENY_RC", proc.returncode, flush=True)
    if proc.stderr:
        print("A7_DENY_STDERR", proc.stderr, flush=True)
    print("PR333_A7_UDP_DENY=DONE", flush=True)


if __name__ == "__main__":
    main()
