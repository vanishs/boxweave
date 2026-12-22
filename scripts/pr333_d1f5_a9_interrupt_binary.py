#!/usr/bin/env python3
"""Interrupt an empty v1.7.1 to d1f5 hop when the installed binary becomes the candidate.

Requires idle v1.7.1, source binary hash, and no candidate hash before apply.
Interrupts only after /usr/local/bin/boxweave matches the reviewed candidate.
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
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
SOURCE = "5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
INSTALLED = Path("/usr/local/bin/boxweave")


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
    for stage in ("DRAINING", "MIGRATING", "ACTIVATING", "SEALED", "STARTING", "COMPLETE"):
        if stage in upper:
            return stage
    if "IDLE" in upper:
        return "IDLE"
    return "UNKNOWN"


def installed_sha() -> str:
    return hashlib.sha256(INSTALLED.read_bytes()).hexdigest()


def kill_apply(apply: subprocess.Popen[str]) -> None:
    os.killpg(apply.pid, signal.SIGTERM)
    time.sleep(0.3)
    try:
        os.killpg(apply.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    apply.wait(timeout=10)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-v171-lab"]:
        raise SystemExit("usage: pr333_d1f5_a9_interrupt_binary.py --exact-empty-v171-lab")
    wrapper = str(CAND / "install.sh")
    binary = CAND / "boxweave"
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    if digest != EXPECT:
        raise SystemExit(f"candidate digest {digest} != {EXPECT}")
    info = run(["/usr/local/bin/boxweave", "build-info"]).stdout
    print("INSTALLED", info.strip(), flush=True)
    if '"version":"1.7.1"' not in info:
        raise SystemExit("lab is not v1.7.1")
    before_sha = installed_sha()
    print("BINARY_BEFORE", before_sha, flush=True)
    if before_sha != SOURCE:
        raise SystemExit("installed binary is not the published v1.7.1 source")
    before_status = status(wrapper)
    before_phase = phase_of(before_status)
    print("STATUS_BEFORE", flush=True)
    print(before_status, flush=True)
    print("PHASE_BEFORE", before_phase, flush=True)
    if before_phase != "IDLE":
        raise SystemExit(f"lab is not idle before apply: {before_phase}")
    plan = run(
        [
            wrapper,
            "--upgrade",
            "--plan",
            "--lan-uplink",
            "@default",
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(binary),
            "--sha256",
            EXPECT,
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
            "--upgrade",
            "--apply",
            "--project",
            "user-1001",
            "--lan-uplink",
            "@default",
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(binary),
            "--sha256",
            EXPECT,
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
    for _ in range(4000):
        observed = status(wrapper)
        observed_phase = phase_of(observed)
        current = installed_sha()
        print("POLL", observed_phase, "binary", current[:16], flush=True)
        if current == EXPECT and before_sha == SOURCE:
            print("INTERRUPT_STATUS", flush=True)
            print(observed, flush=True)
            print("BINARY_AT_INTERRUPT", current, flush=True)
            kill_apply(apply)
            interrupted = True
            break
        if apply.poll() is not None:
            out, err = apply.communicate()
            raise SystemExit(f"apply exited before binary switch\n{out}\n{err}\n{status(wrapper)}")
        time.sleep(0.01)
    if not interrupted:
        apply.wait()
        raise SystemExit("binary-switch interrupt window missed")
    after = status(wrapper)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after, flush=True)
    print("PHASE_AFTER", phase_of(after), flush=True)
    post = installed_sha()
    print("BINARY_AFTER_INTERRUPT", post, flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"], check=False).stdout, flush=True)
    if phase_of(after) == "IDLE":
        raise SystemExit("original transaction completed; interrupt did not hold")
    if post != EXPECT:
        raise SystemExit("installed binary reverted after interrupt")
    print("HELD_REVIEW", review, flush=True)
    print("PR333_A9_INTERRUPT_BINARY=HELD", flush=True)


if __name__ == "__main__":
    main()
