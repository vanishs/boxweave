#!/usr/bin/env python3
"""Reviewed local-candidate install or reseal. A copied binary is not an install.

A first-wave host-preparation plan is reported separately. Apply that digest
before the controller review digests; host-prep apply continues into the
controller plan and does not install the controller by itself.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time

from bob_candidate_pin import check_pin, load_pin
from bob_lab_identity import SHA, check, observe

DIGEST = re.compile(r"[0-9a-f]{64}")
PROJECT = re.compile(r"user-[0-9]+")
INSTALLED = Path("/usr/local/bin/boxweave")
PLAN_KEYS = (
    "host_prep_sha256",
    "host_machine_id_sha256",
    "scoped_fresh_review_sha256",
    "upgrade_review_sha256",
    "project",
    "incus_action",
    "incus_candidate",
)


def service_active(name):
    return subprocess.run(["systemctl", "is-active", "--quiet", name],
                          check=False).returncode == 0


def scoped_lifecycle_socket_ready(seconds=0):
    path = "/run/boxweave-scoped-lifecycle.sock"
    deadline = time.monotonic() + seconds
    while True:
        try:
            st = os.stat(path)
            if stat.S_ISSOCK(st.st_mode) and (st.st_mode & 0o777) == 0o660:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    sock.settimeout(1)
                    sock.connect(path)
                    return True
                finally:
                    sock.close()
        except OSError:
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


def build_commit(binary):
    info = (observe(binary=binary).get("binary") or {}).get("build_info")
    return info.get("commit") if isinstance(info, dict) else None


def refuse_unverified(binary, expect_commit):
    commit = build_commit(binary)
    if commit in (None, "", "unverified"):
        raise ValueError("candidate commit=unverified")
    if commit != expect_commit:
        raise ValueError("candidate build commit mismatch")
    return commit


def copied_binary(pin, expect_commit, mode="fresh"):
    if not INSTALLED.is_file():
        return False
    commit = build_commit(INSTALLED)
    if commit in (None, "", "unverified") or not service_active("boxweave.service"):
        return True
    # Upgrade starts from the currently installed controller, which must
    # remain a real service install. It is not required to already match
    # the new candidate digest.
    if mode == "upgrade":
        return False
    identity = check(observe(binary=INSTALLED), expect_sha256=pin["binary"]["sha256"],
                     expect_build_commit=expect_commit)
    return identity["verdict"] != "MATCH"


def parse_plan(text):
    fields = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key in PLAN_KEYS:
            fields[key] = value.strip()
    return fields


def wrapper_argv(wrapper, args, pin, *, apply):
    argv = ["sh", str(wrapper), "--local-binary", pin["binary"]["path"],
            "--sha256", pin["binary"]["sha256"]]
    argv.append("--upgrade" if args.mode == "upgrade" else "--fresh")
    argv.append("--apply" if apply else "--plan")
    if args.project:
        argv.extend(("--project", args.project))
    if args.lan_uplink:
        argv.extend(("--lan-uplink", args.lan_uplink))
    for prefix in args.lan_protected:
        argv.extend(("--lan-protected", prefix))
    if apply and args.confirm_host_prep_sha256:
        argv.extend(("--confirm-host-prep-sha256", args.confirm_host_prep_sha256))
    elif apply:
        argv.extend(("--confirm-host-sha256", args.confirm_host_sha256))
        if args.mode == "upgrade":
            argv.extend(("--upgrade-review-sha256", args.review_sha256))
        else:
            argv.extend(("--scoped-fresh-review-sha256", args.review_sha256))
    return argv


def run_wrapper(argv):
    proc = subprocess.run(argv, check=False, text=True, capture_output=True)
    return proc.returncode, proc.stdout, proc.stderr


def observe_installed(expect_commit, expect_sha256):
    if not INSTALLED.is_file():
        raise ValueError("installed BoxWeave binary missing")
    identity = check(observe(binary=INSTALLED), expect_sha256=expect_sha256,
                     expect_build_commit=expect_commit, expect_mode="0755")
    commit = build_commit(INSTALLED)
    if commit in (None, "", "unverified"):
        identity["mismatches"] = list(identity.get("mismatches") or []) + ["unverified"]
        identity["verdict"] = "MISMATCH"
    services = {"boxweave.service": service_active("boxweave.service")}
    if Path("/etc/systemd/system/boxweave-scoped-lifecycle.service").exists() or Path(
            "/lib/systemd/system/boxweave-scoped-lifecycle.service").exists():
        services["boxweave-scoped-lifecycle.service"] = service_active(
            "boxweave-scoped-lifecycle.service")
        services["boxweave-scoped-lifecycle.sock"] = scoped_lifecycle_socket_ready(15)
    if not all(services.values()):
        identity["mismatches"] = list(identity.get("mismatches") or []) + ["service"]
        identity["verdict"] = "MISMATCH"
    identity["services"] = services
    identity["scope"] = "INSTALLED_LAB_IDENTITY"
    return identity


def prepare(args):
    if os.geteuid() != 0:
        raise ValueError("root required")
    pin_report = check_pin(args.pin, expect_commit=args.expect_commit)
    if pin_report["verdict"] != "MATCH":
        raise ValueError("candidate pin mismatch")
    pin, _ = load_pin(args.pin)
    refuse_unverified(Path(pin["binary"]["path"]), args.expect_commit)
    if copied_binary(pin, args.expect_commit, args.mode):
        raise ValueError("copied binary is not an installed controller")
    return pin


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-owned-lab", action="store_true", required=True)
    parser.add_argument("--pin", type=Path, required=True)
    parser.add_argument("--expect-commit", required=True)
    parser.add_argument("--action", choices=("plan", "apply", "observe"), default="plan")
    parser.add_argument("--mode", choices=("fresh", "upgrade"), default="fresh")
    parser.add_argument("--project")
    parser.add_argument("--lan-uplink")
    parser.add_argument("--lan-protected", action="append", default=[])
    parser.add_argument("--confirm-host-sha256")
    parser.add_argument("--review-sha256")
    parser.add_argument("--confirm-host-prep-sha256")
    args = parser.parse_args(argv)
    try:
        if not args.pin.is_absolute() or not SHA.fullmatch(args.expect_commit):
            raise ValueError("canonical pin path and exact source commit required")
        if args.project is not None and not PROJECT.fullmatch(args.project):
            raise ValueError("user-UID project required")
        pin = prepare(args)
        wrapper = Path(pin["wrapper"]["path"])
        if args.action == "observe":
            identity = observe_installed(args.expect_commit, pin["binary"]["sha256"])
            print(json.dumps(identity, indent=2, sort_keys=True))
            return 0 if identity["verdict"] == "MATCH" else 1
        if args.action == "apply":
            host_prep = DIGEST.fullmatch(args.confirm_host_prep_sha256 or "")
            controller = args.project and DIGEST.fullmatch(args.confirm_host_sha256 or "") and DIGEST.fullmatch(
                args.review_sha256 or "")
            if not host_prep and not controller:
                raise ValueError("apply requires a reviewed host-prep digest or project and both review digests")
        code, stdout, stderr = run_wrapper(wrapper_argv(wrapper, args, pin, apply=args.action == "apply"))
        report = {
            "scope": "REVIEWED_LAB_INSTALL",
            "action": args.action,
            "mode": args.mode,
            "commit": args.expect_commit,
            "binary_sha256": pin["binary"]["sha256"],
            "wrapper_exit": code,
            "plan": parse_plan(stdout),
        }
        if code != 0:
            report["verdict"] = "REFUSED"
            if stderr.strip():
                report["installer_stderr"] = stderr.strip()[:4096]
            print(json.dumps(report, indent=2, sort_keys=True))
            return 1
        if args.action == "plan" or args.confirm_host_prep_sha256:
            report["verdict"] = "HOST_PREP_PLAN" if report["plan"].get("host_prep_sha256") else "PLAN_ONLY"
            if args.action == "apply" and "HOST_PREP_COMPLETE" in stdout:
                report["host_prep"] = "COMPLETE"
            print(json.dumps(report, indent=2, sort_keys=True))
            return 0
        identity = observe_installed(args.expect_commit, pin["binary"]["sha256"])
        report["identity"] = identity
        report["verdict"] = "MATCH" if identity["verdict"] == "MATCH" else "MISMATCH"
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["verdict"] == "MATCH" else 1
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
