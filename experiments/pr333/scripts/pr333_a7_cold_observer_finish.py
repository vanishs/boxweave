#!/usr/bin/env python3
"""Collect A7 observer and control logs after the cold-boot window."""
from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

OBS_LOG = Path("/root/pr333/a7-cold-observe.jsonl")
CTL_LOG = Path("/root/pr333/a7-cold-control.jsonl")
OBS_PID = Path("/root/pr333/a7-cold-observe.pid")
CTL_PID = Path("/root/pr333/a7-cold-control.pid")


def stop(pidfile: Path) -> None:
    if not pidfile.exists():
        return
    pid = int(pidfile.read_text().strip())
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    pidfile.unlink()


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-observer-lab"]:
        raise SystemExit("usage: pr333_a7_cold_observer_finish.py --exact-observer-lab")
    stop(CTL_PID)
    stop(OBS_PID)
    print("A7_COLD_OBSERVE_LOG", flush=True)
    print(OBS_LOG.read_text() if OBS_LOG.exists() else "MISSING", end="", flush=True)
    print("A7_COLD_CONTROL_LOG_TAIL", flush=True)
    if CTL_LOG.exists():
        lines = CTL_LOG.read_text().splitlines()
        print("\n".join(lines[:3] + lines[-5:]), flush=True)
        print("A7_COLD_CONTROL_LINES", len(lines), flush=True)
    else:
        print("MISSING", flush=True)
    print("PR333_A7_COLD_OBSERVER_FINISH=DONE", flush=True)


if __name__ == "__main__":
    main()
