#!/usr/bin/env python3
"""Prove the A3 observer bind can receive local control packets.

Starts observe in the background, then sends control to the same address.
Does not reboot or change policy.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

OBSERVER = Path("/root/pr333/lan_boot_observer.py")


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 5 or sys.argv[1] != "--exact-observer-lab":
        raise SystemExit("usage: pr333_a7_observer_selfcheck.py --exact-observer-lab IP PORT TOKEN")
    ip, port, token = sys.argv[2], sys.argv[3], sys.argv[4]
    observe_log = Path("/root/pr333/a7-selfcheck-observe.jsonl")
    control_log = Path("/root/pr333/a7-selfcheck-control.jsonl")
    observe = subprocess.Popen(
        ["python3", str(OBSERVER), "observe", ip, port, token, "--seconds", "20"],
        stdout=observe_log.open("w"),
        stderr=subprocess.STDOUT,
    )
    time.sleep(1)
    control = subprocess.run(
        ["python3", str(OBSERVER), "control", ip, port, token, "--seconds", "8"],
        stdout=control_log.open("w"),
        stderr=subprocess.STDOUT,
        text=True,
    )
    print("A7_SELFCHECK_CONTROL_RC", control.returncode, flush=True)
    rc = observe.wait(timeout=30)
    print("A7_SELFCHECK_OBSERVE_RC", rc, flush=True)
    print(observe_log.read_text(), end="", flush=True)
    print("A7_SELFCHECK_CONTROL_LOG", flush=True)
    print(control_log.read_text(), end="", flush=True)
    if rc == 0:
        print("PR333_A7_OBSERVER_SELFCHECK=PASS", flush=True)
        return
    print("PR333_A7_OBSERVER_SELFCHECK=FAIL", flush=True)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
