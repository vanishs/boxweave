#!/usr/bin/env python3
"""Stop a nested controller host while inner work is in flight, then unlock.

Creates a second-layer BoxWeave host on an installed lab, leaves an inner Exec
running, stops and starts that host from the lab controller, and unlocks any
UNKNOWN that the nested controller or the lab stop records. Never prints a
token and never settles UNKNOWN as part of unlock.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from bob_unknown_unlock_nested import (
    candidate_wrapper,
    cleanup_box,
    create_ready_box,
    ensure_lab_lowlevel,
    guest_enforce,
    incus_exec,
    incus_push,
    inspect_and_unlock,
    installed_commit,
    prepare_inherited_enforce_host,
    refuse,
    require_succeeded,
    wait_guest_ready_native,
    wait_nested_controller_ready,
    wait_operation,
)
from mcp_testkit import LoopbackMCP, MCPError, MCPToolError, token_from_receipt, token_receipt_id


HOST_SCRIPTS = (
    "bob_candidate_pin.py",
    "bob_lab_identity.py",
    "bob_lab_install.py",
    "bob_lab_image.sh",
    "bob_inner_token.sh",
    "mcp_testkit.py",
    "bob_unknown_evidence.py",
    "bob_unknown_unlock_parent_stop.py",
)


def install_nested_controller(src, project, host, expect_commit, report):
    wait_guest_ready_native(project, host)
    setup = src / "scripts" / "bob_nested_host_setup.sh"
    incus_push(project, host, setup, "/root/bob_nested_host_setup.sh", "0755")
    setup_run = incus_exec(project, host, ["/bin/sh", "/root/bob_nested_host_setup.sh", "--exact-nesting-host"], timeout=600)
    if setup_run.returncode != 0 or "BOB_NESTED_HOST_SETUP=PASS" not in (setup_run.stdout or ""):
        refuse("nested host setup failed: " + ((setup_run.stderr or setup_run.stdout) or "")[:800])
    account = incus_exec(project, host, ["/bin/sh", "-c",
        "set -eu; test ! -e /var/lib/boxweave; test ! -e /usr/local/bin/boxweave; "
        "! getent passwd boxweave; mkdir -m 0755 /var/lib/boxweave; "
        "mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade; "
        "useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave; "
        "chmod 0700 /var/lib/boxweave/home; id -u boxweave"], timeout=60)
    if account.returncode != 0:
        refuse("nested service account setup failed: " + ((account.stderr or account.stdout) or "")[:800])
    inner_uid = (account.stdout or "").strip().splitlines()[-1]
    inner_project = "user-" + inner_uid
    binary = Path("/usr/local/bin/boxweave")
    wrapper = candidate_wrapper(src)
    incus_exec(project, host, ["mkdir", "-p", "/root/unknown-unlock-src/scripts"], timeout=30)
    incus_push(project, host, binary, "/root/boxweave-candidate", "0755")
    incus_push(project, host, wrapper, "/root/unknown-unlock-src/install.sh", "0755")
    installer = src / "scripts" / "install_core.py"
    if installer.is_file() and "source wrapper requires" in wrapper.read_text(encoding="utf-8", errors="replace"):
        incus_push(project, host, installer, "/root/unknown-unlock-src/scripts/install_core.py", "0644")
    for rel in HOST_SCRIPTS:
        mode = "0755" if rel.endswith(".sh") or rel.endswith(".py") else "0644"
        source = (Path(__file__).resolve().parent if rel.startswith("bob_unknown_") else src / "scripts") / rel
        if not source.is_file():
            refuse("nested delivery missing " + rel)
        incus_push(project, host, source, "/root/unknown-unlock-src/scripts/" + rel, mode)
    pin = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_candidate_pin.py", "write",
        "--binary", "/root/boxweave-candidate",
        "--wrapper", "/root/unknown-unlock-src/install.sh",
        "--commit", expect_commit, "--output", "/root/unknown-unlock-pin.json",
    ], timeout=60)
    if pin.returncode != 0:
        refuse("nested candidate pin failed: " + ((pin.stderr or pin.stdout) or "")[:800])
    uplink_run = incus_exec(project, host, ["ip", "-4", "route", "show", "default"], timeout=20)
    uplink_parts = (uplink_run.stdout or "").split()
    if uplink_run.returncode != 0 or "dev" not in uplink_parts:
        refuse("nested default IPv4 route has no device")
    uplink = uplink_parts[uplink_parts.index("dev") + 1]
    plan = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_lab_install.py",
        "--exact-owned-lab", "--pin", "/root/unknown-unlock-pin.json",
        "--expect-commit", expect_commit, "--action", "plan", "--mode", "fresh",
        "--lan-uplink", uplink,
    ], timeout=180)
    if plan.returncode != 0:
        refuse("nested install plan failed: " + ((plan.stderr or plan.stdout) or "")[:800])
    plan_json = json.loads(plan.stdout)
    fields = plan_json.get("plan") or {}
    host_sha = fields.get("host_machine_id_sha256")
    review = fields.get("scoped_fresh_review_sha256")
    if not host_sha or not review:
        refuse("nested install plan missed review fields")
    apply = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_lab_install.py",
        "--exact-owned-lab", "--pin", "/root/unknown-unlock-pin.json",
        "--expect-commit", expect_commit, "--action", "apply", "--mode", "fresh",
        "--project", inner_project,
        "--confirm-host-sha256", host_sha, "--review-sha256", review,
        "--lan-uplink", uplink,
    ], timeout=300)
    if apply.returncode != 0:
        refuse("nested install apply failed: " + ((apply.stderr or apply.stdout) or "")[:800])
    image = incus_exec(project, host, [
        "/bin/sh", "/root/unknown-unlock-src/scripts/bob_lab_image.sh",
        "--exact-nested-lab", inner_project,
    ], timeout=300)
    if image.returncode != 0:
        refuse("nested image import failed: " + ((image.stderr or image.stdout) or "")[:800])
    token_run = incus_exec(project, host, [
        "/bin/sh", "/root/unknown-unlock-src/scripts/bob_inner_token.sh",
        "--exact-installed-lab", inner_project, "/root/unknown-unlock-token.receipt",
    ], timeout=60)
    if token_run.returncode != 0:
        refuse("nested token create failed: " + ((token_run.stderr or token_run.stdout) or "")[:800])
    enforce = incus_exec(project, host, ["/bin/cat", "/proc/1/attr/current"], timeout=20)
    if (enforce.stdout or "").strip().endswith("(enforce)"):
        lowlevel = incus_exec(project, host, [
            "incus", "project", "set", inner_project, "restricted.containers.lowlevel", "allow",
        ], timeout=30)
        if lowlevel.returncode != 0:
            refuse("nested lowlevel allow failed: " + ((lowlevel.stderr or lowlevel.stdout) or "")[:400])
        report["nested_lab_lowlevel"] = True
    report["nested_project"] = inner_project
    report["checks"]["nested_controller_install"] = "PASS"
    return inner_project


def run_parent_stop(host, project, phase, run_id, expect_commit, report_path):
    result = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_unknown_unlock_parent_stop.py",
        "--exact-installed-lab",
        "--receipt", "/root/unknown-unlock-token.receipt",
        "--expect-commit", expect_commit,
        "--phase", phase,
        "--run-id", run_id,
        "--report", report_path,
        "--box-name", "unlock-parent",
    ], timeout=300)
    if result.returncode != 0:
        refuse("parent-stop " + phase + " failed: " + ((result.stderr or result.stdout) or "")[:1200])
    return json.loads(result.stdout)


def stop_nested_host(client, host_id, run_id, report):
    try:
        stop = client.call("box_stop", {
            "box_id": host_id,
            "timeout_seconds": 1,
            "idempotency_key": "unknown-unlock-parent-host-stop-" + run_id,
        }).structured
    except MCPToolError as exc:
        refuse("nested host stop was refused: " + str((exc.diagnostic or {}).get("code") or exc))
    stop = wait_operation(client, stop["operation_id"], 120)
    stop_op = (stop or {}).get("operation") or stop or {}
    report["nested_host_stop_operation_id"] = stop_op.get("operation_id") or stop.get("operation_id")
    report["nested_host_stop_state"] = stop_op.get("state")
    if stop_op.get("state") == "UNKNOWN":
        inspect_and_unlock(client, stop_op, host_id,
                           "unknown-unlock-parent-host-stop-unlock-" + run_id,
                           report, "nested_host_stop")
        report["checks"]["nested_host_stop_unknown_produced"] = "PASS"
    elif stop_op.get("state") == "SUCCEEDED":
        report["checks"]["nested_host_stop_recorded"] = "PASS"
        report["nested_host_stop_note"] = "nested host stop left SUCCEEDED rather than UNKNOWN"
    else:
        refuse("nested host stop ended as " + str(stop_op.get("state")))
    deadline = time.monotonic() + 240
    native = ""
    while time.monotonic() < deadline:
        box = client.call("box_get", {"box_id": host_id}).structured
        native = ((box.get("box") or {}).get("native_state") or "")
        if native == "Stopped":
            break
        time.sleep(1)
    report["nested_host_native_after_stop"] = native
    if native != "Stopped" and native != "Running":
        refuse("nested host native state after stop was " + str(native))
    if native == "Running":
        report["nested_host_stop_note"] = (
            (report.get("nested_host_stop_note") or "") +
            "; native instance remained Running after the stop wait"
        ).strip("; ")
    else:
        started = wait_operation(client, client.call("box_start", {
            "box_id": host_id,
            "idempotency_key": "unknown-unlock-parent-host-start-" + run_id,
        }).structured["operation_id"], 180)
        require_succeeded(started, "start nested host")
    ready = wait_operation(client, client.call("box_wait_ready", {
        "box_id": host_id,
        "idempotency_key": "unknown-unlock-parent-host-ready-" + run_id,
    }).structured["operation_id"], 180)
    require_succeeded(ready, "ready nested host")
    box = client.call("box_get", {"box_id": host_id}).structured
    native = ((box.get("box") or {}).get("native_state") or "")
    if native != "Running":
        started = wait_operation(client, client.call("box_start", {
            "box_id": host_id,
            "idempotency_key": "unknown-unlock-parent-host-start-after-ready-" + run_id,
        }).structured["operation_id"], 180)
        require_succeeded(started, "start nested host after delayed stop")
        ready = wait_operation(client, client.call("box_wait_ready", {
            "box_id": host_id,
            "idempotency_key": "unknown-unlock-parent-host-ready-after-start-" + run_id,
        }).structured["operation_id"], 180)
        require_succeeded(ready, "ready nested host after delayed stop")
    report["checks"]["nested_host_restarted"] = "PASS"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-installed-lab", action="store_true", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--expect-commit", required=True)
    parser.add_argument("--project", default="user-1001")
    parser.add_argument("--run-id", default="r3")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=Path("/root/unknown-unlock-src"))
    parser.add_argument("--host-name", default="unlock-parent-host")
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        refuse("root required")
    if not args.receipt.is_absolute() or not args.report.is_absolute() or not args.source.is_absolute():
        refuse("canonical absolute paths required")
    if args.report.exists():
        refuse("report path already exists")
    info = installed_commit()
    if info.get("commit") != args.expect_commit or info.get("state_schema") != 10:
        refuse("installed candidate identity differs")
    token_id = token_receipt_id(args.receipt)
    token = token_from_receipt(args.receipt)
    lab_lowlevel = ensure_lab_lowlevel(args.project)
    apparmor = "unchanged" if lab_lowlevel or guest_enforce() else None
    report = {
        "scope": "UNKNOWN_UNLOCK_PARENT_STOP_LAB",
        "commit": args.expect_commit,
        "token_id": token_id,
        "project": args.project,
        "run_id": args.run_id,
        "lab_lowlevel": lab_lowlevel,
        "checks": {},
    }
    if not args.source.is_dir():
        refuse("source checkout missing")
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        try:
            host_id = create_ready_box(
                client, args.host_name, "unknown-unlock-parent-host-" + args.run_id,
                cpu=3, memory_mib=4096, disk_gib=20, nesting=True, apparmor=apparmor)
            report["nested_host_id"] = host_id
            report["checks"]["nested_host_create"] = "PASS"
        except (MCPError, MCPToolError, ValueError) as exc:
            report["nested_host_create_error"] = str(exc)[:400]
            report["checks"]["nested_host_create"] = "NATIVE_START_REFUSED"
            listed = subprocess.check_output(
                ["incus", "--project", args.project, "list", args.host_name, "--format", "csv", "-c", "n"],
                text=True, timeout=30).strip()
            if listed:
                subprocess.check_call(["incus", "--project", args.project, "delete", "-f", args.host_name], timeout=60)
            prepare_inherited_enforce_host(args.project, args.host_name)
            host_id = ""
            report["nested_host_route"] = "NATIVE_INHERITED_ENFORCE"
    install_nested_controller(args.source, args.project, args.host_name, args.expect_commit, report)
    prepared = run_parent_stop(
        args.host_name, args.project, "prepare", args.run_id, args.expect_commit,
        "/root/unknown-unlock-parent-stop-prepare.json")
    report["parent_stop_prepare"] = prepared
    report["checks"]["parent_stop_prepared"] = "PASS"
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        if host_id:
            stop_nested_host(client, host_id, args.run_id, report)
        else:
            subprocess.check_call(
                ["incus", "--project", args.project, "stop", args.host_name, "--force"], timeout=60)
            subprocess.check_call(
                ["incus", "--project", args.project, "start", args.host_name], timeout=60)
            wait_nested_controller_ready(args.project, args.host_name)
            report["checks"]["nested_host_restarted"] = "PASS"
            report["nested_host_stop_note"] = "native inherited-enforce host was force-stopped"
    wait_nested_controller_ready(args.project, args.host_name)
    finished = run_parent_stop(
        args.host_name, args.project, "finish", args.run_id, args.expect_commit,
        "/root/unknown-unlock-parent-stop-finish.json")
    report["parent_stop_finish"] = finished
    finish_checks = finished.get("checks") or {}
    if any(value != "PASS" for value in finish_checks.values()):
        refuse("parent-stop finish checks were not PASS")
    report["checks"]["parent_stop_finish"] = "PASS"
    if host_id:
        with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
            cleanup_box(client, host_id, "unknown-unlock-parent-host-cleanup-" + args.run_id)
            report["checks"]["nested_host_cleanup"] = "PASS"
    else:
        subprocess.check_call(["incus", "--project", args.project, "delete", "-f", args.host_name], timeout=60)
        report["checks"]["nested_host_cleanup"] = "PASS"
    dumped = json.dumps(report, indent=2, sort_keys=True)
    if token in dumped:
        refuse("refusing to print a token")
    args.report.write_text(dumped + "\n", encoding="utf-8")
    print(dumped)
    failed = [name for name, value in report["checks"].items() if value not in ("PASS", "NATIVE_START_REFUSED")]
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (MCPError, OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError, json.JSONDecodeError) as exc:
        message = str(exc)
        print("ERROR: nested parent-stop UNKNOWN unlock acceptance failed", file=sys.stderr)
        if "token" not in message.lower():
            print(message, file=sys.stderr)
        sys.exit(2)
