#!/usr/bin/env python3
"""Interrupt a reviewed empty LAN hop after a fresh stage transition.

Records the original idle status and LAN record first. Interrupts only after
the intended original reports a new MIGRATING/ACTIVATING/DRAINING stage that
was absent before apply. A pre-existing LAN record is not treated as the
interrupt window. Does not resume. Resume is a separate original.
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
STAGES = ("MIGRATING", "ACTIVATING", "DRAINING", "PREPARING")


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
    for stage in STAGES:
        if stage in upper:
            return stage
    if "IDLE" in upper:
        return "IDLE"
    return "UNKNOWN"


def record_state() -> dict:
    out: dict = {
        "final_exists": RECORD.exists(),
        "tmp_exists": TMP.exists(),
        "final_size": RECORD.stat().st_size if RECORD.exists() else None,
        "tmp_size": TMP.stat().st_size if TMP.exists() else None,
        "final_complete": False,
        "tmp_complete": False,
        "final_sha256": None,
        "tmp_sha256": None,
    }
    for complete_key, hash_key, path in (
        ("final_complete", "final_sha256", RECORD),
        ("tmp_complete", "tmp_sha256", TMP),
    ):
        if path.exists():
            raw = path.read_bytes()
            out[hash_key] = __import__("hashlib").sha256(raw).hexdigest()
            try:
                data = json.loads(raw)
            except ValueError:
                out[complete_key] = False
                continue
            out[complete_key] = isinstance(data, dict) and bool(data.get("Digest")) and raw.endswith(b"\n")
    return out


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 4 or sys.argv[1] != "--exact-empty-lan-lab":
        raise SystemExit("usage: pr333_d1f5_a9_interrupt_migrating.py --exact-empty-lan-lab WRAPPER PLAN_ARGS...")
    wrapper = sys.argv[2]
    plan_args = sys.argv[3:]
    if not os.access(wrapper, os.X_OK):
        raise SystemExit("wrapper is not executable")
    print("INVENTORY_BEFORE", flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"]).stdout, flush=True)
    before_status = status(wrapper)
    before_phase = phase_of(before_status)
    before_record = record_state()
    print("STATUS_BEFORE", flush=True)
    print(before_status, flush=True)
    print("PHASE_BEFORE", before_phase, flush=True)
    print("RECORD_BEFORE", json.dumps(before_record, sort_keys=True), flush=True)
    if before_phase not in ("IDLE", "UNKNOWN"):
        raise SystemExit(f"lab is not idle before apply: {before_phase}")
    if before_phase != "IDLE":
        raise SystemExit("upgrade-status did not report a fresh idle phase")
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
    observed_phase = before_phase
    for _ in range(400):
        observed = status(wrapper)
        observed_phase = phase_of(observed)
        state = record_state()
        fresh_stage = observed_phase in STAGES and observed_phase != before_phase
        new_tmp = state["tmp_exists"] and not before_record["tmp_exists"]
        new_final = state["final_exists"] and not before_record["final_exists"]
        print(
            "POLL",
            observed_phase,
            "tmp",
            state["tmp_exists"],
            "final",
            state["final_exists"],
            flush=True,
        )
        if fresh_stage or new_tmp or new_final:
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
    print("PHASE_AFTER", phase_of(after), flush=True)
    post = record_state()
    print("RECORD_AFTER_INTERRUPT", json.dumps(post, sort_keys=True), flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"], check=False).stdout, flush=True)
    if phase_of(after) == "IDLE":
        raise SystemExit("original transaction completed; interrupt did not hold")
    if post["final_exists"] and not post["final_complete"]:
        raise SystemExit("final LAN record is present but incomplete")
    print("HELD_REVIEW", review, flush=True)
    print("PR333_A9_INTERRUPT_MIGRATING=HELD", flush=True)


if __name__ == "__main__":
    main()
