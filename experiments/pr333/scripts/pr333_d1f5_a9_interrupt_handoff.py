#!/usr/bin/env python3
"""Interrupt an empty d1f5 to v1.7.1 hop when the downgrade handoff file appears.

Requires idle candidate, no handoff file before apply. Interrupts when
/var/lib/boxweave/upgrade/boxweave-forward-downgrade-handoff-v1.json appears.
Does not resume.
"""
from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

CAND = Path("/root/pr333/candidate")
REL = Path("/root/pr333/v171/boxweave-v1.7.1-linux-amd64")
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
TARGET = "5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f"
FENCE = Path("/var/lib/boxweave/upgrade/boxweave-forward-upgrade-v1.json")
HANDOFF = Path("/var/lib/boxweave/upgrade/boxweave-forward-downgrade-handoff-v1.json")
RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")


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


def phase_of(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("{") and "phase" in stripped:
            try:
                data = json.loads(stripped)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("phase"):
                return str(data["phase"])
        if stripped.startswith("phase="):
            return stripped.split("=", 1)[1].strip()
    upper = text.upper()
    for stage in ("DRAINING", "MIGRATING", "ACTIVATING", "SEALED", "STARTING", "COMPLETE", "HANDOFF"):
        if stage in upper:
            return stage
    if "IDLE" in upper:
        return "IDLE"
    return "UNKNOWN"


def state() -> dict:
    return {
        "fence": FENCE.exists(),
        "handoff": HANDOFF.exists(),
        "record": RECORD.exists(),
        "binary": hashlib.sha256(Path("/usr/local/bin/boxweave").read_bytes()).hexdigest(),
    }


def kill_apply(apply: subprocess.Popen[str]) -> None:
    os.killpg(apply.pid, signal.SIGTERM)
    time.sleep(0.3)
    try:
        os.killpg(apply.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    apply.wait(timeout=10)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-lan-lab"]:
        raise SystemExit("usage: pr333_d1f5_a9_interrupt_handoff.py --exact-empty-lan-lab")
    wrapper = str(CAND / "install.sh")
    digest = hashlib.sha256((CAND / "boxweave").read_bytes()).hexdigest()
    if digest != EXPECT:
        raise SystemExit(f"candidate digest {digest} != {EXPECT}")
    target = hashlib.sha256(REL.read_bytes()).hexdigest()
    if target != TARGET:
        raise SystemExit(f"v1.7.1 digest {target} != {TARGET}")
    info = run(["/usr/local/bin/boxweave", "build-info"]).stdout
    print("INSTALLED", info.strip(), flush=True)
    if '"lan_protocol":"scoped-lan-v1"' not in info:
        raise SystemExit("lab is not on the LAN candidate")
    before_status = status(wrapper)
    before_phase = phase_of(before_status)
    before = state()
    print("STATUS_BEFORE", flush=True)
    print(before_status, flush=True)
    print("PHASE_BEFORE", before_phase, flush=True)
    print("STATE_BEFORE", json.dumps(before, sort_keys=True), flush=True)
    if before_phase != "IDLE":
        raise SystemExit(f"lab is not idle before apply: {before_phase}")
    if before["handoff"] or before["fence"]:
        raise SystemExit("handoff or fence already present before downgrade")
    plan = run(
        [
            wrapper,
            "--downgrade",
            "--plan",
            "--local-binary",
            str(REL),
            "--sha256",
            TARGET,
        ]
    ).stdout
    print(plan, flush=True)
    host = field(plan, "host_machine_id_sha256")
    review = field(plan, "upgrade_review_sha256")
    if len(host) != 64 or len(review) != 64:
        raise SystemExit("plan digests missing")
    print("REVIEW", review, flush=True)
    apply = subprocess.Popen(
        [
            wrapper,
            "--downgrade",
            "--apply",
            "--project",
            "user-1001",
            "--local-binary",
            str(REL),
            "--sha256",
            TARGET,
            "--confirm-host-sha256",
            host,
            "--upgrade-review-sha256",
            review,
        ],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    interrupted = False
    for _ in range(6000):
        current = state()
        if current["handoff"] and not before["handoff"]:
            observed = status(wrapper)
            print("INTERRUPT_STATUS", flush=True)
            print(observed, flush=True)
            print("STATE_AT_INTERRUPT", json.dumps(current, sort_keys=True), flush=True)
            kill_apply(apply)
            interrupted = True
            break
        if apply.poll() is not None:
            out, err = apply.communicate()
            raise SystemExit(f"apply exited before handoff\n{out}\n{err}\n{status(wrapper)}")
        time.sleep(0.005)
    if not interrupted:
        apply.wait()
        raise SystemExit("handoff interrupt window missed")
    after = status(wrapper)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after, flush=True)
    print("PHASE_AFTER", phase_of(after), flush=True)
    post = state()
    print("STATE_AFTER_INTERRUPT", json.dumps(post, sort_keys=True), flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"], check=False).stdout, flush=True)
    if not post["handoff"]:
        raise SystemExit("handoff file disappeared after interrupt")
    if phase_of(after) == "IDLE" and not post["fence"]:
        print("HANDOFF_AFTER_COMPLETE", flush=True)
    print("HELD_REVIEW", review, flush=True)
    print("PR333_A9_INTERRUPT_HANDOFF=HELD", flush=True)


if __name__ == "__main__":
    main()
