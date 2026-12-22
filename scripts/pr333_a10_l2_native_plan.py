#!/usr/bin/env python3
"""PR #333 A10 read-only candidate native-plan on the owned L2 lab.

Pushes the matching candidate into pr333-a10-l2 and runs native-plan.
Does not apply bootstrap, install BoxWeave, weaken AppArmor, or print tokens.
Optional --apply-reviewed DIGEST applies only a matching reviewed native plan.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

NAME = "pr333-a10-l2"
PROJECT = "user-1001"
CANDIDATE = Path("/root/pr333/candidate-f04549ad/boxweave")
INSTALLER = Path("/root/pr333/candidate-f04549ad/install.sh")
REMOTE_BIN = "/root/pr333/boxweave-candidate"
REMOTE_INSTALL = "/root/pr333/install.sh"
PKG = "1:7.8-ubuntu24.04-202612181622"


def run(argv: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def incus(*args: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return run(["incus", "--project", PROJECT, *args], timeout=timeout)


def main() -> None:
    apply_digest = ""
    args = sys.argv[1:]
    if args[:1] == ["--exact-installed-lab"] and len(args) == 1:
        pass
    elif args[:1] == ["--exact-installed-lab"] and len(args) == 3 and args[1] == "--apply-reviewed":
        apply_digest = args[2]
    else:
        raise SystemExit(
            "usage: pr333_a10_l2_native_plan.py --exact-installed-lab [--apply-reviewed DIGEST]"
        )
    if os.geteuid() != 0:
        raise SystemExit("root required")
    if not CANDIDATE.is_file() or not INSTALLER.is_file():
        raise SystemExit("matching candidate missing")
    digest = subprocess.check_output(["sha256sum", str(CANDIDATE)], text=True).split()[0]
    print("CANDIDATE_SHA256", digest, flush=True)
    listed = incus("list", NAME, "--format", "csv", "-c", "ns")
    print("L2_LIST", listed.stdout.strip(), "rc", listed.returncode, flush=True)
    if listed.returncode != 0 or not listed.stdout.startswith(NAME + ",RUNNING"):
        raise SystemExit("L2 lab is not running")
    push_bin = incus("file", "push", str(CANDIDATE), f"{NAME}{REMOTE_BIN}", "--mode", "0755")
    print("PUSH_BIN_RC", push_bin.returncode, flush=True)
    if push_bin.returncode != 0:
        sys.stderr.write(push_bin.stderr)
        raise SystemExit("candidate push failed")
    push_inst = incus("file", "push", str(INSTALLER), f"{NAME}{REMOTE_INSTALL}", "--mode", "0755")
    print("PUSH_INSTALL_RC", push_inst.returncode, flush=True)
    if push_inst.returncode != 0:
        sys.stderr.write(push_inst.stderr)
        raise SystemExit("installer push failed")
    remote_sha = incus("exec", NAME, "--", "sha256sum", REMOTE_BIN)
    print("REMOTE_SHA", remote_sha.stdout.strip(), "rc", remote_sha.returncode, flush=True)
    if digest not in remote_sha.stdout:
        raise SystemExit("remote candidate digest mismatch")
    plan = incus(
        "exec",
        NAME,
        "--",
        REMOTE_BIN,
        "native-plan",
        "-incus-package-version",
        PKG,
        timeout=180,
    )
    print("NATIVE_PLAN_RC", plan.returncode, flush=True)
    sys.stdout.write(plan.stdout)
    sys.stderr.write(plan.stderr)
    if plan.returncode != 0:
        print("PR333_A10_L2_NATIVE_PLAN=BLOCKED", flush=True)
        raise SystemExit(plan.returncode)
    report = json.loads(plan.stdout)
    print("NATIVE_PLAN_MODE", report.get("mode"), flush=True)
    print("NATIVE_PLAN_SHA256", report.get("plan_sha256"), flush=True)
    print("PR333_A10_L2_NATIVE_PLAN=PASS", flush=True)
    if not apply_digest:
        return
    if apply_digest != report.get("plan_sha256"):
        raise SystemExit("reviewed digest does not match current native plan")
    if report.get("mode") not in {
        "compatible-user-provision-review",
        "compatible-uninitialized-review",
        "reuse-existing-daemon",
        "fresh-install-proposed",
    }:
        raise SystemExit(f"unsupported native plan mode {report.get('mode')}")
    boot = incus(
        "exec",
        NAME,
        "--",
        REMOTE_BIN,
        "native-bootstrap",
        "-incus-package-version",
        PKG,
        "-native-plan-sha256",
        apply_digest,
        "-approve-native-bootstrap",
        timeout=300,
    )
    print("NATIVE_BOOTSTRAP_RC", boot.returncode, flush=True)
    sys.stdout.write(boot.stdout)
    sys.stderr.write(boot.stderr)
    if boot.returncode != 0:
        print("PR333_A10_L2_NATIVE_BOOTSTRAP=BLOCKED", flush=True)
        raise SystemExit(boot.returncode)
    print("PR333_A10_L2_NATIVE_BOOTSTRAP=PASS", flush=True)


if __name__ == "__main__":
    main()
