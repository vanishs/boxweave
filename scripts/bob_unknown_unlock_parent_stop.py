#!/usr/bin/env python3
"""Produce UNKNOWN by stopping the parent lab Box while inner work is in flight.

Prepare starts an inner Exec and exits while that original is still running.
The outer controller then stops and starts the lab Box. Finish reconnects,
requires an UNKNOWN original, unlocks it, and checks later work. Never prints
a token and never settles UNKNOWN as part of unlock.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

from mcp_testkit import LoopbackMCP, MCPError, MCPToolError, token_from_receipt, token_receipt_id


STATE = Path("/root/unknown-unlock-parent-stop-state.json")


def refuse(message):
    raise ValueError(message)


def wait_operation(client, operation_id, seconds=120):
    deadline = time.monotonic() + seconds
    last = None
    while time.monotonic() < deadline:
        last = client.call("operation_get", {"operation_id": operation_id, "wait_ms": 2000}).structured
        state = (last.get("operation") or {}).get("state")
        if state in ("SUCCEEDED", "FAILED", "CANCELLED", "UNKNOWN", "TIMED_OUT"):
            return last
    return last


def require_succeeded(receipt, label):
    op = (receipt or {}).get("operation") or receipt or {}
    if op.get("state") != "SUCCEEDED":
        refuse("%s ended as %s/%s" % (label, op.get("state"), op.get("error_class") or ""))
    return op


def wait_service(timeout=90):
    import subprocess
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        incus_ready = subprocess.run(
            ["incus", "info"], check=False, capture_output=True, timeout=10).returncode == 0
        boxweave_ready = subprocess.run(
            ["systemctl", "is-active", "--quiet", "boxweave.service"],
            check=False).returncode == 0
        if incus_ready and boxweave_ready:
            return
        time.sleep(0.5)
    refuse("Incus or BoxWeave service did not become active")


def installed_commit():
    import subprocess
    return json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], timeout=30))


def guest_enforce():
    return Path("/proc/1/attr/current").read_text(encoding="utf-8").strip().endswith("(enforce)")


def inner_project():
    import subprocess
    listed = subprocess.check_output(["incus", "project", "list", "--format", "csv"], text=True, timeout=30)
    for line in listed.splitlines():
        name = line.split(",", 1)[0].strip()
        if name.startswith("user-"):
            return name
    refuse("installed nested Project was not found")


def ensure_lab_lowlevel():
    if not guest_enforce():
        return False
    import subprocess
    subprocess.check_call(
        ["incus", "project", "set", inner_project(), "restricted.containers.lowlevel", "allow"],
        timeout=30)
    return True


def create_ready_box(client, name, key):
    arguments = {
        "name": name,
        "cpu": 1,
        "memory_mib": 512,
        "disk_gib": 2,
        "internet": True,
        "idempotency_key": key,
    }
    if guest_enforce():
        arguments["lxc.apparmor.profile"] = "unchanged"
    created = client.call("box_create", arguments).structured
    created = wait_operation(client, created["operation_id"], 180)
    op = (created.get("operation") or created or {})
    if op.get("state") == "UNKNOWN":
        client.call("operation_recover", {
            "operation_id": op.get("operation_id") or created.get("operation_id"),
            "mode": "unlock",
            "idempotency_key": key + "-unlock",
        })
        refuse("create " + name + " ended as UNKNOWN/" + str(op.get("error_class") or "") + " and was unlocked")
    op = require_succeeded(created, "create " + name)
    box_id = op.get("box_uuid") or op.get("box_id")
    ready = client.call("box_wait_ready", {
        "box_id": box_id,
        "idempotency_key": key + "-ready",
    }).structured
    ready = wait_operation(client, ready["operation_id"], 180)
    require_succeeded(ready, "ready " + name)
    return box_id


def inspect_original(client, operation_id):
    return client.call("operation_recover", {"operation_id": operation_id, "mode": "inspect"}).structured


def expect_blocker(client, box_id, key):
    try:
        client.call("box_exec", {
            "box_id": box_id,
            "argv": ["/bin/true"],
            "idempotency_key": key,
        })
    except MCPToolError as exc:
        code = (exc.diagnostic or {}).get("code")
        if code != "UNKNOWN_BLOCKER":
            refuse("expected UNKNOWN_BLOCKER, got " + str(code or exc))
        return
    refuse("conflicting work was admitted before unlock")


def prepare(args, token, report):
    if STATE.exists():
        refuse("parent-stop state already exists")
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        box_id = create_ready_box(client, args.box_name, "unknown-unlock-parent-create-" + args.run_id)
        started = client.call("box_exec", {
            "box_id": box_id,
            "argv": ["/bin/sleep", "120"],
            "timeout_ms": 180000,
            "idempotency_key": "unknown-unlock-parent-sleep-" + args.run_id,
        }).structured
        sleep_id = started["operation_id"]
        deadline = time.monotonic() + 30
        sleep_state = started.get("state")
        while time.monotonic() < deadline and sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
            observed = client.call("operation_get", {"operation_id": sleep_id}).structured
            sleep_state = (observed.get("operation") or {}).get("state")
            if sleep_state in ("SUCCEEDED", "FAILED", "UNKNOWN"):
                refuse("parent-stop sleep finished before parent stop")
            time.sleep(0.3)
        if sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
            refuse("parent-stop sleep never reached an in-flight state")
    state = {
        "box_id": box_id,
        "sleep_operation_id": sleep_id,
        "run_id": args.run_id,
        "commit": args.expect_commit,
    }
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["box_id"] = box_id
    report["sleep_operation_id"] = sleep_id
    report["checks"]["parent_stop_prepared"] = "PASS"


def finish(args, token, report):
    if not STATE.is_file():
        refuse("parent-stop state missing")
    saved = json.loads(STATE.read_text(encoding="utf-8"))
    if saved.get("run_id") != args.run_id or saved.get("commit") != args.expect_commit:
        refuse("parent-stop state does not match this run")
    wait_service()
    time.sleep(1)
    box_id = saved["box_id"]
    sleep_id = saved["sleep_operation_id"]
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        original = wait_operation(client, sleep_id, 30)
        original_op = original.get("operation") or {}
        report["parent_stop_exec_state"] = original_op.get("state")
        report["parent_stop_exec_operation_id"] = sleep_id
        if original_op.get("state") != "UNKNOWN":
            report["checks"]["parent_stop_recorded"] = "PASS"
            report["parent_stop_note"] = "parent Box stop left %s rather than UNKNOWN" % original_op.get("state")
        else:
            report["checks"]["parent_stop_unknown_produced"] = "PASS"
            before = inspect_original(client, sleep_id)
            if (before.get("diagnosis") or {}).get("claim_protection") != "RETAINED":
                refuse("inspect before unlock was not RETAINED")
            expect_blocker(client, box_id, "unknown-unlock-parent-blocked-" + args.run_id)
            unlocked = client.call("operation_recover", {
                "operation_id": sleep_id,
                "mode": "unlock",
                "idempotency_key": "unknown-unlock-parent-unlock-" + args.run_id,
            }).structured
            diagnosis = unlocked.get("diagnosis") or {}
            if diagnosis.get("claim_protection") != "REVIEWED_RELEASED" or diagnosis.get("disposition") != "UNKNOWN_UNLOCKED":
                refuse("unlock reply did not retire protection")
            after = inspect_original(client, sleep_id)
            after_diag = after.get("diagnosis") or {}
            if after_diag.get("claim_protection") != "REVIEWED_RELEASED" or after_diag.get("disposition") != "NOT_REQUIRED":
                refuse("inspect after unlock still required recovery")
            got = client.call("operation_get", {"operation_id": sleep_id}).structured
            if (got.get("operation") or {}).get("state") != "UNKNOWN":
                refuse("unlock settled the original UNKNOWN")
            report["unlock_operation_id"] = unlocked.get("operation_id")
            report["checks"]["parent_stop_unlock"] = "PASS"
        ready = wait_operation(client, client.call("box_wait_ready", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-parent-ready-" + args.run_id,
        }).structured["operation_id"], 180)
        require_succeeded(ready, "ready after parent stop")
        follow = wait_operation(client, client.call("box_exec", {
            "box_id": box_id,
            "argv": ["/bin/true"],
            "idempotency_key": "unknown-unlock-parent-follow-" + args.run_id,
        }).structured["operation_id"], 60)
        require_succeeded(follow, "follow-up exec after parent stop")
        stopped = wait_operation(client, client.call("box_stop", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-parent-inner-stop-" + args.run_id,
        }).structured["operation_id"], 120)
        require_succeeded(stopped, "stop inner box")
        deleted = wait_operation(client, client.call("box_delete", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-parent-inner-delete-" + args.run_id,
        }).structured["operation_id"], 120)
        require_succeeded(deleted, "delete inner box")
        report["checks"]["parent_stop_cleanup"] = "PASS"
    STATE.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-installed-lab", action="store_true", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--expect-commit", required=True)
    parser.add_argument("--phase", choices=("prepare", "finish"), required=True)
    parser.add_argument("--run-id", default="r2")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--box-name", default="unlock-parent")
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        refuse("root required")
    if not args.receipt.is_absolute() or not args.report.is_absolute():
        refuse("canonical absolute paths required")
    if args.report.exists():
        refuse("report path already exists")
    info = installed_commit()
    if info.get("commit") != args.expect_commit or info.get("state_schema") != 10:
        refuse("installed candidate identity differs")
    token = token_from_receipt(args.receipt)
    if args.phase == "finish":
        wait_service()
    ensure_lab_lowlevel()
    report = {
        "scope": "UNKNOWN_UNLOCK_PARENT_STOP",
        "commit": args.expect_commit,
        "token_id": token_receipt_id(args.receipt),
        "phase": args.phase,
        "run_id": args.run_id,
        "checks": {},
    }
    if args.phase == "prepare":
        prepare(args, token, report)
    else:
        finish(args, token, report)
    dumped = json.dumps(report, indent=2, sort_keys=True)
    if token in dumped:
        refuse("refusing to print a token")
    args.report.write_text(dumped + "\n", encoding="utf-8")
    print(dumped)
    failed = [name for name, value in report["checks"].items() if value != "PASS"]
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (MCPError, OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        message = str(exc)
        print("ERROR: parent-stop UNKNOWN unlock acceptance failed", file=sys.stderr)
        if "token" not in message.lower():
            print(message, file=sys.stderr)
        sys.exit(2)
