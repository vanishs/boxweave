#!/usr/bin/env python3
"""Interrupt an empty scoped full uninstall after the original audit starts.

Kills the apply process group once the STARTED audit exists, then resumes
the original retirement with --resume-plan/--resume. Does not start a
second uninstall.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

PROJECT = "user-1001"
AUDIT = Path("/var/lib/boxweave/maintenance/boxweave-uninstall-v1-audit.json")
UNINSTALL = "/root/pr333/src/uninstall.sh"


def run(argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, check=check, text=True, capture_output=True)


def plan() -> dict:
    out = run(["sh", UNINSTALL, "--scoped", "--plan", "--project", PROJECT, "--details"]).stdout
    payload = json.loads(out)
    if payload.get("ready") is not True:
        raise SystemExit(f"uninstall plan not ready: {payload.get('blockers')}")
    for key in ("host_machine_id_sha256", "review_sha256", "snapshot_sha256"):
        if len(payload.get(key) or "") != 64:
            raise SystemExit(f"missing {key}")
    return payload


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-lan-lab"]:
        raise SystemExit("usage: pr333_a8_interrupt_uninstall.py --exact-empty-lan-lab")
    if not Path("/usr/local/bin/boxweave").exists():
        raise SystemExit("controller not installed")
    if not Path(UNINSTALL).is_file() or not Path("/root/pr333/src/scripts/uninstall_core.py").is_file():
        raise SystemExit("matching uninstaller source missing")
    print("INVENTORY_BEFORE", flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"]).stdout, flush=True)
    before = plan()
    print("UNINSTALL_PLAN_READY", before.get("review_sha256"), flush=True)
    apply = subprocess.Popen(
        [
            "sh",
            UNINSTALL,
            "--scoped",
            "--full",
            "--project",
            PROJECT,
            "--approve-local",
            "--confirm-host-sha256",
            before["host_machine_id_sha256"],
            "--confirm-review-sha256",
            before["review_sha256"],
            "--expect-snapshot-sha256",
            before["snapshot_sha256"],
        ],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    interrupted = False
    deadline = time.time() + 120
    while time.time() < deadline:
        if AUDIT.exists():
            try:
                audit = json.loads(AUDIT.read_text())
            except json.JSONDecodeError:
                audit = {}
            if audit.get("status") == "STARTED" and apply.poll() is None:
                os.killpg(apply.pid, signal.SIGTERM)
                time.sleep(0.2)
                try:
                    os.killpg(apply.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                apply.wait(timeout=10)
                interrupted = True
                break
        if apply.poll() is not None:
            out = apply.stdout.read() if apply.stdout else ""
            raise SystemExit(f"uninstall exited before interrupt\n{out}")
        time.sleep(0.02)
    if not interrupted:
        try:
            os.killpg(apply.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        raise SystemExit("uninstall interrupt window missed")
    if not AUDIT.exists():
        raise SystemExit("original uninstall audit missing after interrupt")
    audit = json.loads(AUDIT.read_text())
    print("AUDIT_AFTER_INTERRUPT", json.dumps({"status": audit.get("status"), "review": audit.get("review_sha256")}, sort_keys=True), flush=True)
    if audit.get("status") == "COMPLETE":
        raise SystemExit("uninstall completed; interrupt did not hold")
    resume_plan = run(["sh", UNINSTALL, "--scoped", "--resume-plan", "--project", PROJECT, "--details"], check=False)
    print("RESUME_PLAN_RC", resume_plan.returncode, flush=True)
    print(resume_plan.stdout, resume_plan.stderr, flush=True)
    if resume_plan.returncode != 0:
        raise SystemExit("resume-plan failed")
    payload = json.loads(resume_plan.stdout)
    if payload.get("ready") is not True:
        raise SystemExit(f"resume plan not ready: {payload.get('blockers')}")
    resume = run(
        [
            "sh",
            UNINSTALL,
            "--scoped",
            "--resume",
            "--project",
            PROJECT,
            "--approve-local",
            "--confirm-host-sha256",
            payload["host_machine_id_sha256"],
            "--confirm-review-sha256",
            payload["review_sha256"],
            "--expect-snapshot-sha256",
            payload["snapshot_sha256"],
        ],
        check=False,
    )
    print("RESUME_RC", resume.returncode, flush=True)
    print(resume.stdout, resume.stderr, flush=True)
    if resume.returncode != 0:
        raise SystemExit(f"resume failed: {resume.returncode}")
    if Path("/usr/local/bin/boxweave").exists():
        raise SystemExit("controller binary remained after resumed uninstall")
    if Path("/var/lib/boxweave/scoped/lan-boundary.json").exists():
        raise SystemExit("LAN record remained after resumed uninstall")
    print("PR333_A8_INTERRUPT_UNINSTALL=PASS", flush=True)


if __name__ == "__main__":
    main()
