#!/usr/bin/env python3
"""Interrupt a reviewed LAN upgrade after the MIGRATING phase starts.

Starts apply, waits until upgrade-status reports MIGRATING, records whether
the LAN record is absent, unpublished, or complete, then kills that process
group. Does not resume. Resume is a separate original against the held
review. Used to prove record publication cannot leave a truncated final.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")
TMP = Path("/var/lib/boxweave/scoped/.lan-boundary.json.tmp")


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


def record_state() -> dict:
    out: dict = {
        "final_exists": RECORD.exists(),
        "tmp_exists": TMP.exists(),
        "final_size": RECORD.stat().st_size if RECORD.exists() else None,
        "tmp_size": TMP.stat().st_size if TMP.exists() else None,
        "final_complete": False,
        "tmp_complete": False,
    }
    for key, path in (("final_complete", RECORD), ("tmp_complete", TMP)):
        if path.exists():
            raw = path.read_bytes()
            try:
                data = json.loads(raw)
            except ValueError:
                out[key] = False
                continue
            out[key] = isinstance(data, dict) and bool(data.get("Digest")) and raw.endswith(b"\n")
    return out


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 4 or sys.argv[1] != "--exact-empty-lan-lab":
        raise SystemExit("usage: pr333_a9_interrupt_migrating.py --exact-empty-lan-lab WRAPPER PLAN_ARGS...")
    wrapper = sys.argv[2]
    plan_args = sys.argv[3:]
    if not os.access(wrapper, os.X_OK):
        raise SystemExit("wrapper is not executable")
    print("INVENTORY_BEFORE", flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"]).stdout, flush=True)
    print("RECORD_BEFORE", json.dumps(record_state(), sort_keys=True), flush=True)
    plan = run([wrapper, "--plan", *plan_args]).stdout
    print(plan, flush=True)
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
    observed = ""
    for _ in range(200):
        observed = status(wrapper)
        state = record_state()
        if "MIGRATING" in observed or "ACTIVATING" in observed or state["final_exists"] or state["tmp_exists"]:
            print("INTERRUPT_STATUS", flush=True)
            print(observed, flush=True)
            print("RECORD_AT_INTERRUPT", json.dumps(state, sort_keys=True), flush=True)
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
        time.sleep(0.05)
    if not interrupted:
        apply.wait()
        raise SystemExit("interrupt window missed")
    after = status(wrapper)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after, flush=True)
    post = record_state()
    print("RECORD_AFTER_INTERRUPT", json.dumps(post, sort_keys=True), flush=True)
    if '"phase": "IDLE"' in after or '"phase":"IDLE"' in after:
        raise SystemExit("original transaction completed; interrupt did not hold")
    if post["final_exists"] and not post["final_complete"]:
        raise SystemExit("final LAN record is present but incomplete")
    print("HELD_REVIEW", review, flush=True)
    print("PR333_A9_INTERRUPT_MIGRATING=HELD", flush=True)


if __name__ == "__main__":
    main()
