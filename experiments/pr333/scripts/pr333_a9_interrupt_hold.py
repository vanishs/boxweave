#!/usr/bin/env python3
"""Interrupt a reviewed upgrade/downgrade and leave the original in progress.

Starts apply, waits for a durable in-progress phase, kills that process
group, and prints the original review SHA. Does not resume. Used to
prove a LAN override on upgrade-resume is refused against the original.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

PHASES = ("DRAINING", "SEALED", "MIGRATING", "ACTIVATING", "VERIFYING", "HANDOFF", "STAGED", "STARTING")


def run(argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, check=check, text=True, capture_output=True)


def field(text: str, name: str) -> str:
    prefix = name + "="
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.split("=", 1)[1].strip()
    raise SystemExit(f"missing {name}")


def status(wrapper: str) -> str:
    proc = run([wrapper, "--upgrade-status"], check=False)
    return (proc.stdout or "") + (proc.stderr or "")


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 4 or sys.argv[1] != "--exact-empty-lan-lab":
        raise SystemExit("usage: pr333_a9_interrupt_hold.py --exact-empty-lan-lab WRAPPER PLAN_ARGS...")
    wrapper = sys.argv[2]
    plan_args = sys.argv[3:]
    if not os.access(wrapper, os.X_OK):
        raise SystemExit("wrapper is not executable")
    print("INVENTORY_BEFORE", flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"]).stdout, flush=True)
    plan = run([wrapper, "--plan", *plan_args]).stdout
    host = field(plan, "host_machine_id_sha256")
    review = field(plan, "upgrade_review_sha256")
    if len(host) != 64 or len(review) != 64:
        raise SystemExit("plan digests missing")
    print("REVIEW", review, flush=True)
    apply = subprocess.Popen(
        [
            wrapper,
            "--apply",
            "--project",
            "user-1001",
            "--confirm-host-sha256",
            host,
            "--upgrade-review-sha256",
            review,
            *plan_args,
        ],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    interrupted = False
    for _ in range(80):
        observed = status(wrapper)
        if any(phase in observed for phase in PHASES):
            print("INTERRUPT_STATUS", flush=True)
            print(observed, flush=True)
            os.killpg(apply.pid, signal.SIGTERM)
            time.sleep(0.3)
            try:
                os.killpg(apply.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            apply.wait(timeout=10)
            interrupted = True
            break
        if apply.poll() is not None:
            out, err = apply.communicate()
            raise SystemExit(f"apply exited before interrupt window\n{out}\n{err}\n{status(wrapper)}")
        time.sleep(0.25)
    if not interrupted:
        apply.wait()
        raise SystemExit("interrupt window missed")
    after = status(wrapper)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after, flush=True)
    if '"phase": "IDLE"' in after or '"phase":"IDLE"' in after:
        raise SystemExit("original transaction completed; interrupt did not hold")
    print("PR333_A9_INTERRUPT_HOLD=PASS review=" + review, flush=True)


if __name__ == "__main__":
    main()
