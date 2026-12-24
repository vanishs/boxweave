#!/usr/bin/env python3
"""First-wave nanny install and uninstall acceptance on an owned empty lab host.

This helper never disables AppArmor, never formats disks, and never treats a
copied binary as an installed controller. Plan is read-only after Python exists.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys

DIGEST = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
FIRST_WAVE = {
    ("ubuntu", "24.04"),
    ("ubuntu", "26.04"),
    ("debian", "12"),
    ("debian", "13"),
}


def refuse(message):
    raise ValueError(message)


def os_release():
    values = {}
    for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value.strip().strip('"')
    return values


def run(argv, timeout=1800):
    proc = subprocess.run(argv, check=False, text=True, capture_output=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def fields(text):
    found = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        found[key.strip()] = value.strip()
    return found


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_lab(args):
    if os.geteuid() != 0:
        refuse("root required")
    if not Path("/run/systemd/system").is_dir():
        refuse("systemd is required")
    info = os_release()
    if (info.get("ID"), info.get("VERSION_ID")) not in FIRST_WAVE:
        refuse("first-wave Ubuntu 24.04/26.04 or Debian 12/13 required")
    source = Path(args.source)
    wrapper = source / "install.sh"
    binary = Path(args.binary)
    if not source.is_absolute() or not wrapper.is_file():
        refuse("absolute source checkout with install.sh required")
    if not binary.is_absolute() or not binary.is_file() or binary.is_symlink():
        refuse("absolute regular candidate binary required")
    if file_sha256(binary) != args.sha256:
        refuse("candidate SHA256 mismatch")
    if args.expect_commit and (source / ".git").exists():
        head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
        if head != args.expect_commit:
            refuse("source commit mismatch")
    return wrapper, binary


def install_plan(wrapper, binary, sha):
    code, stdout, stderr = run(["sh", str(wrapper), "--plan", "--fresh",
                                "--local-binary", str(binary), "--sha256", sha])
    return code, stdout, stderr, fields(stdout)


def apply_host_prep(wrapper, binary, sha, digest):
    return run(["sh", str(wrapper), "--apply", "--fresh", "--local-binary", str(binary),
                "--sha256", sha, "--confirm-host-prep-sha256", digest])


def apply_controller(wrapper, binary, sha, plan):
    project = plan.get("project") or ("user-" + str(pwd.getpwnam("boxweave").pw_uid))
    return run(["sh", str(wrapper), "--apply", "--fresh", "--project", project,
                "--local-binary", str(binary), "--sha256", sha,
                "--confirm-host-sha256", plan["host_machine_id_sha256"],
                "--scoped-fresh-review-sha256", plan["scoped_fresh_review_sha256"]])


def observe_installed():
    project = "user-" + str(pwd.getpwnam("boxweave").pw_uid)
    doctor = subprocess.run(
        ["runuser", "-u", "boxweave", "--", "/usr/local/bin/boxweave", "doctor",
         "-project", project],
        check=False, text=True, capture_output=True, timeout=90)
    status = {
        "project": project,
        "service": subprocess.run(["systemctl", "is-active", "--quiet", "boxweave.service"],
                                  check=False).returncode == 0,
        "socket": Path("/var/lib/incus/unix.socket.user").exists(),
        "incus": subprocess.run(["incus", "version"], check=False, text=True,
                                capture_output=True, timeout=15).stdout,
        "storage": subprocess.run(["incus", "storage", "show", "default"], check=False, text=True,
                                  capture_output=True, timeout=15).stdout,
        "doctor_exit": doctor.returncode,
        "apparmor": Path("/proc/1/attr/current").read_text(encoding="utf-8").strip(),
    }
    try:
        payload = json.loads(doctor.stdout)
    except json.JSONDecodeError:
        payload = {}
    status["doctor_ready"] = bool(payload.get("ready") and payload.get("mcp_ready")
                                  and payload.get("native", {}).get("ready"))
    status["incus_supported"] = "7." in status["incus"] or "8." in status["incus"]
    driver = ""
    for line in status["storage"].splitlines():
        if line.startswith("driver:"):
            driver = line.split(":", 1)[1].strip()
            break
    status["storage_driver"] = driver
    status["verdict"] = "MATCH" if (status["service"] and status["socket"] and status["doctor_ready"]
                                    and status["incus_supported"] and driver) else "MISMATCH"
    return status


def uninstall_controller(source):
    wrapper = Path(source) / "uninstall.sh"
    project = "user-" + str(pwd.getpwnam("boxweave").pw_uid)
    code, stdout, stderr = run(["sh", str(wrapper), "--scoped", "--plan",
                                "--project", project, "--details"])
    if code != 0:
        return code, stdout, stderr, {}
    plan = json.loads(stdout)
    if plan.get("ready") is not True:
        refuse("retirement plan is not ready")
    apply = run(["sh", str(wrapper), "--scoped", "--full", "--project", project,
                 "--approve-local",
                 "--confirm-host-sha256", plan["host_machine_id_sha256"],
                 "--confirm-review-sha256", plan["review_sha256"],
                 "--expect-snapshot-sha256", plan["snapshot_sha256"]])
    return apply[0], apply[1], apply[2], plan


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-owned-lab", action="store_true", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--binary", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--expect-commit")
    parser.add_argument("--action", choices=("plan", "install", "verify", "uninstall", "full"),
                        default="plan")
    args = parser.parse_args(argv)
    report = {"scope": "NANNY_LAB_ACCEPTANCE", "action": args.action}
    try:
        if not DIGEST.fullmatch(args.sha256):
            refuse("exact candidate SHA256 required")
        if args.expect_commit and not SHA.fullmatch(args.expect_commit):
            refuse("exact source commit required")
        wrapper, binary = require_lab(args)
        if args.action in ("plan", "install", "full") and Path("/usr/local/bin/boxweave").exists():
            refuse("populated BoxWeave controller; use a new empty lab")
        if args.action == "plan":
            code, stdout, stderr, plan = install_plan(wrapper, binary, args.sha256)
            report.update({"wrapper_exit": code, "plan": plan, "stdout": stdout[-4000:]})
            if code != 0:
                report["verdict"] = "REFUSED"
                report["stderr"] = stderr[-4000:]
                print(json.dumps(report, indent=2, sort_keys=True))
                return 1
            report["verdict"] = "HOST_PREP_PLAN" if plan.get("host_prep_sha256") else "PLAN_ONLY"
            print(json.dumps(report, indent=2, sort_keys=True))
            return 0
        if args.action in ("install", "full"):
            code, stdout, stderr, plan = install_plan(wrapper, binary, args.sha256)
            report["initial_plan"] = plan
            if code != 0:
                report.update({"verdict": "REFUSED", "stderr": stderr[-4000:], "stdout": stdout[-4000:]})
                print(json.dumps(report, indent=2, sort_keys=True))
                return 1
            if plan.get("host_prep_sha256"):
                prep = apply_host_prep(wrapper, binary, args.sha256, plan["host_prep_sha256"])
                report["host_prep_exit"] = prep[0]
                report["host_prep_stdout"] = prep[1][-4000:]
                if prep[0] != 0:
                    report.update({"verdict": "HOST_PREP_FAILED", "stderr": prep[2][-4000:]})
                    print(json.dumps(report, indent=2, sort_keys=True))
                    return 1
                plan = fields(prep[1])
                if not plan.get("scoped_fresh_review_sha256"):
                    code, stdout, stderr, plan = install_plan(wrapper, binary, args.sha256)
                    if code != 0:
                        report.update({"verdict": "CONTROLLER_PLAN_FAILED", "stderr": stderr[-4000:]})
                        print(json.dumps(report, indent=2, sort_keys=True))
                        return 1
            applied = apply_controller(wrapper, binary, args.sha256, plan)
            report["install_exit"] = applied[0]
            report["install_stdout"] = applied[1][-4000:]
            if applied[0] != 0:
                report.update({"verdict": "INSTALL_FAILED", "stderr": applied[2][-4000:]})
                print(json.dumps(report, indent=2, sort_keys=True))
                return 1
            report["installed"] = observe_installed()
            planned_driver = (report.get("initial_plan") or {}).get("storage_driver")
            if planned_driver and report["installed"].get("storage_driver") != planned_driver:
                report["installed"]["verdict"] = "MISMATCH"
                report["installed"]["planned_storage_driver"] = planned_driver
            if report["installed"]["verdict"] != "MATCH":
                report["verdict"] = "INSTALL_UNVERIFIED"
                print(json.dumps(report, indent=2, sort_keys=True))
                return 1
            if args.action == "install":
                report["verdict"] = "MATCH"
                print(json.dumps(report, indent=2, sort_keys=True))
                return 0
        if args.action == "verify":
            report["installed"] = observe_installed()
            report["verdict"] = report["installed"]["verdict"]
            print(json.dumps(report, indent=2, sort_keys=True))
            return 0 if report["verdict"] == "MATCH" else 1
        if args.action in ("uninstall", "full"):
            code, stdout, stderr, plan = uninstall_controller(args.source)
            report["uninstall_exit"] = code
            report["uninstall_plan"] = plan
            report["uninstall_stdout"] = stdout[-4000:]
            incus_present = Path("/usr/bin/incus").exists() or Path("/usr/sbin/incus").exists()
            controller_gone = not Path("/usr/local/bin/boxweave").exists()
            apparmor_enabled = Path("/sys/module/apparmor/parameters/enabled").read_text(encoding="utf-8").strip()
            report["incus_retained"] = incus_present
            report["controller_removed"] = controller_gone
            report["apparmor_enabled"] = apparmor_enabled
            if code != 0 or not incus_present or not controller_gone or not apparmor_enabled.startswith("Y"):
                report["verdict"] = "UNINSTALL_FAILED"
                report["stderr"] = stderr[-4000:]
                print(json.dumps(report, indent=2, sort_keys=True))
                return 1
            report["verdict"] = "MATCH"
            print(json.dumps(report, indent=2, sort_keys=True))
            return 0
        refuse("unsupported action")
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
