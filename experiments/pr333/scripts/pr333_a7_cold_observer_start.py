#!/usr/bin/env python3
"""Start background A7 observer and independent control on the A3 lab.

Leaves both processes running so the packet lab can cold-boot.
Does not reboot anything.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

OBSERVER = Path("/root/pr333/lan_boot_observer.py")
OBS_LOG = Path("/root/pr333/a7-cold-observe.jsonl")
CTL_LOG = Path("/root/pr333/a7-cold-control.jsonl")
OBS_PID = Path("/root/pr333/a7-cold-observe.pid")
CTL_PID = Path("/root/pr333/a7-cold-control.pid")


def start(argv: list[str], log: Path, pidfile: Path) -> int:
    handle = log.open("w")
    proc = subprocess.Popen(argv, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
    pidfile.write_text(str(proc.pid) + "\n")
    return proc.pid


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 5 or sys.argv[1] != "--exact-observer-lab":
        raise SystemExit("usage: pr333_a7_cold_observer_start.py --exact-observer-lab IP PORT TOKEN")
    ip, port, token = sys.argv[2], sys.argv[3], sys.argv[4]
    for path in (OBS_PID, CTL_PID):
        if path.exists():
            raise SystemExit(f"stale pidfile {path}")
    obs = start(
        ["python3", str(OBSERVER), "observe", ip, port, token, "--seconds", "240"],
        OBS_LOG,
        OBS_PID,
    )
    time.sleep(1)
    ctl = start(
        ["python3", str(OBSERVER), "control", ip, port, token, "--seconds", "240"],
        CTL_LOG,
        CTL_PID,
    )
    time.sleep(2)
    os.kill(obs, 0)
    os.kill(ctl, 0)
    received = OBS_LOG.read_text()
    print("A7_COLD_OBSERVE_PID", obs, flush=True)
    print("A7_COLD_CONTROL_PID", ctl, flush=True)
    print(received, end="", flush=True)
    if '"role": "control"' not in received:
        raise SystemExit("control packets did not arrive at observer")
    print("PR333_A7_COLD_OBSERVER_START=PASS", flush=True)


if __name__ == "__main__":
    main()
