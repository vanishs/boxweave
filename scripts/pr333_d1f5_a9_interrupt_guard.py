#!/usr/bin/env python3
"""Interrupt an empty v1.7.1 to d1f5 hop when the first LAN guard table appears.

Requires idle status, no LAN record, and no bw_lan_* table before apply.
Interrupts only after a new inet bw_lan_* table is observed. Does not resume.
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

RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")
TMP = Path("/var/lib/boxweave/scoped/.lan-boundary.json.tmp")
CAND = Path("/root/pr333/candidate")
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"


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


def lan_tables() -> list[str]:
    proc = run(["nft", "list", "tables"], check=False)
    names: list[str] = []
    for line in (proc.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "table" and parts[2].startswith("bw_lan_"):
            names.append(parts[2])
    return names


def record_state() -> dict:
    return {
        "final_exists": RECORD.exists(),
        "tmp_exists": TMP.exists(),
        "final_size": RECORD.stat().st_size if RECORD.exists() else None,
        "tmp_size": TMP.stat().st_size if TMP.exists() else None,
        "tables": lan_tables(),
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
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-v171-lab"]:
        raise SystemExit("usage: pr333_d1f5_a9_interrupt_guard.py --exact-empty-v171-lab")
    wrapper = str(CAND / "install.sh")
    binary = CAND / "boxweave"
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    if digest != EXPECT:
        raise SystemExit(f"candidate digest {digest} != {EXPECT}")
    info = run(["/usr/local/bin/boxweave", "build-info"]).stdout
    print("INSTALLED", info.strip(), flush=True)
    if '"version":"1.7.1"' not in info:
        raise SystemExit("lab is not v1.7.1")
    before_status = status(wrapper)
    before_phase = phase_of(before_status)
    before = record_state()
    print("STATUS_BEFORE", flush=True)
    print(before_status, flush=True)
    print("PHASE_BEFORE", before_phase, flush=True)
    print("STATE_BEFORE", json.dumps(before, sort_keys=True), flush=True)
    if before_phase != "IDLE":
        raise SystemExit(f"lab is not idle before apply: {before_phase}")
    if before["final_exists"] or before["tmp_exists"] or before["tables"]:
        raise SystemExit("LAN record or guard table already present before upgrade")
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
    for _ in range(2000):
        observed = status(wrapper)
        observed_phase = phase_of(observed)
        state = record_state()
        print(
            "POLL",
            observed_phase,
            "tables",
            ",".join(state["tables"]) or "-",
            "final",
            state["final_exists"],
            flush=True,
        )
        if state["tables"] and not before["tables"]:
            print("INTERRUPT_STATUS", flush=True)
            print(observed, flush=True)
            print("STATE_AT_INTERRUPT", json.dumps(state, sort_keys=True), flush=True)
            kill_apply(apply)
            interrupted = True
            break
        if apply.poll() is not None:
            out, err = apply.communicate()
            raise SystemExit(f"apply exited before guard table\n{out}\n{err}\n{status(wrapper)}")
        time.sleep(0.02)
    if not interrupted:
        apply.wait()
        raise SystemExit("guard interrupt window missed")
    after = status(wrapper)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after, flush=True)
    print("PHASE_AFTER", phase_of(after), flush=True)
    post = record_state()
    print("STATE_AFTER_INTERRUPT", json.dumps(post, sort_keys=True), flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"], check=False).stdout, flush=True)
    if phase_of(after) == "IDLE":
        raise SystemExit("original transaction completed; interrupt did not hold")
    if not post["tables"]:
        raise SystemExit("guard table disappeared after interrupt")
    print("HELD_REVIEW", review, flush=True)
    print("PR333_A9_INTERRUPT_GUARD=HELD", flush=True)


if __name__ == "__main__":
    main()
