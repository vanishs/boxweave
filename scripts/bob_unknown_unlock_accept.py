#!/usr/bin/env python3
"""Installed UNKNOWN unlock acceptance on a disposable nested controller.

Produces one real UNKNOWN by interrupting an in-flight inner Exec, then
checks that unlock only retires protection. Never prints a token, never
replays the original mutation, and never changes Incus as part of unlock.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from mcp_testkit import LoopbackMCP, MCPError, MCPToolError, token_from_receipt, token_receipt_id


def refuse(message):
    raise ValueError(message)


def wait_operation(client, operation_id, seconds=90):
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


def wait_service(timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        active = subprocess.run(["systemctl", "is-active", "--quiet", "boxweave.service"],
                                check=False).returncode == 0
        if active:
            return
        time.sleep(0.5)
    refuse("inner BoxWeave service did not become active")


def installed_commit():
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], timeout=30))
    return info


def native_box(name, project):
    out = subprocess.check_output(
        ["incus", "--project", project, "list", name, "--format", "json"], timeout=30)
    rows = json.loads(out)
    if len(rows) != 1 or rows[0].get("name") != name:
        refuse("inner native box identity differs")
    return rows[0]


def call_ok(client, name, arguments):
    return client.call(name, arguments).structured


def expect_blocker(client, name, arguments):
    try:
        client.call(name, arguments)
    except MCPToolError as exc:
        code = (exc.diagnostic or {}).get("code")
        if code != "UNKNOWN_BLOCKER":
            refuse("expected UNKNOWN_BLOCKER, got " + str(code or exc))
        return exc.diagnostic
    refuse("conflicting work was admitted before unlock")


def listed_unknown(client, operation_id):
    cursor = ""
    while True:
        args = {"state": "UNKNOWN", "limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("operation_list", args).structured.get("page") or {}
        for item in page.get("operations") or []:
            if item.get("operation_id") == operation_id:
                return item
        cursor = page.get("next_cursor") or ""
        if not cursor:
            refuse("UNKNOWN original missing from operation_list")


def require_released_history(client, operation_id, label, replay=None):
    got = client.call("operation_get", {"operation_id": operation_id}).structured
    got_op = got.get("operation") or {}
    if got_op.get("state") != "UNKNOWN":
        refuse(label + " original left UNKNOWN")
    if (got_op.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(label + " operation_get still asked for host-local review")
    listed = listed_unknown(client, operation_id)
    if (listed.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(label + " operation_list still asked for host-local review")
    if replay is not None:
        replay_op = replay.get("operation") or replay
        if replay_op.get("operation_id") != operation_id or replay_op.get("state") != "UNKNOWN":
            refuse(label + " same-key replay did not return the original UNKNOWN")
        if (replay_op.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
            refuse(label + " same-key replay still asked for host-local review")
    overview = client.call("box_activity_get", {"view": "overview", "limit": 50}).structured
    activity = overview.get("activity") or overview
    found = None
    for item in activity.get("operations") or []:
        if item.get("operation_id") == operation_id:
            found = item
            break
    if found is None:
        refuse(label + " unlocked original missing from activity overview")
    if (found.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(label + " activity overview still asked for host-local review")
    evidence = client.call("box_activity_get", {"view": "evidence", "operation_id": operation_id}).structured
    ev = ((evidence.get("activity") or evidence).get("evidence") or {})
    original = ev.get("original") or {}
    if (original.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(label + " activity evidence still asked for host-local review")
    limitations = ev.get("limitations") or []
    if "HOST_LOCAL_REVIEW_NO_REPLAY" in limitations or "PROTECTION_RETAINED_NO_REPLAY" in limitations:
        refuse(label + " activity evidence still marked protection retained")


def find_unknown(client, box_id):
    page = client.call("operation_list", {"state": "UNKNOWN", "limit": 50}).structured.get("page") or {}
    items = page.get("operations") or []
    matches = [item for item in items if item.get("box_uuid") == box_id or item.get("box_id") == box_id]
    cursor = page.get("next_cursor") or ""
    while cursor and not matches:
        page = client.call("operation_list", {"state": "UNKNOWN", "limit": 50, "cursor": cursor}).structured.get("page") or {}
        items = page.get("operations") or []
        matches.extend(item for item in items if item.get("box_uuid") == box_id or item.get("box_id") == box_id)
        cursor = page.get("next_cursor") or ""
    if len(matches) != 1:
        refuse("expected exactly one UNKNOWN for the inner box")
    return matches[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-installed-lab", action="store_true", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--expect-commit", required=True)
    parser.add_argument("--project", default="user-1001")
    parser.add_argument("--box-name", default="unlock-inner")
    parser.add_argument("--run-id", default="001")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--uninstall-wrapper", type=Path, default=Path("/root/unknown-unlock-src/uninstall.sh"))
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        refuse("root required")
    if not args.receipt.is_absolute() or not args.report.is_absolute():
        refuse("canonical absolute receipt and report paths required")
    if args.report.exists():
        refuse("report path already exists")

    info = installed_commit()
    if info.get("commit") != args.expect_commit or info.get("state_schema") != 10:
        refuse("installed candidate identity differs")

    token_id = token_receipt_id(args.receipt)
    token = token_from_receipt(args.receipt)
    run = args.run_id
    if not run or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in run):
        refuse("run-id must be a short token")
    report = {
        "scope": "UNKNOWN_UNLOCK_ACCEPT",
        "commit": args.expect_commit,
        "token_id": token_id,
        "project": args.project,
        "run_id": run,
        "checks": {},
    }

    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        created = call_ok(client, "box_create", {
            "name": args.box_name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 2,
            "internet": True,
            "idempotency_key": "unknown-unlock-inner-create-" + run,
        })
        created = wait_operation(client, created["operation_id"], 120)
        require_succeeded(created, "inner box create")
        box_id = created["operation"].get("box_uuid") or created["operation"].get("box_id")
        report["inner_box_id"] = box_id
        report["create_operation_id"] = created["operation"]["operation_id"]

        ready = call_ok(client, "box_wait_ready", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-inner-ready-" + run,
        })
        ready = wait_operation(client, ready["operation_id"], 120)
        require_succeeded(ready, "inner box wait_ready")

        before_native = native_box(args.box_name, args.project)
        report["native_before"] = {
            "name": before_native.get("name"),
            "status": before_native.get("status"),
        }

        started = call_ok(client, "box_exec", {
            "box_id": box_id,
            "argv": ["/bin/sleep", "90"],
            "timeout_ms": 120000,
            "idempotency_key": "unknown-unlock-inner-sleep-" + run,
        })
        sleep_id = started["operation_id"]
        report["sleep_operation_id"] = sleep_id
        deadline = time.monotonic() + 30
        sleep_state = started.get("state")
        while time.monotonic() < deadline and sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
            observed = client.call("operation_get", {"operation_id": sleep_id}).structured
            sleep_state = (observed.get("operation") or {}).get("state")
            if sleep_state in ("SUCCEEDED", "FAILED", "UNKNOWN"):
                refuse("sleep exec finished before controller interrupt")
            time.sleep(0.3)
        if sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
            refuse("sleep exec never reached an in-flight state")

        subprocess.check_call(["systemctl", "restart", "boxweave.service"])
        wait_service()
        time.sleep(1)

    # Reconnect after the controller restart. The original token remains valid.
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        original = wait_operation(client, sleep_id, 30)
        original_op = original.get("operation") or {}
        if original_op.get("state") != "UNKNOWN":
            # Restart may settle the original if the native exec already ended.
            found = find_unknown(client, box_id)
            sleep_id = found["operation_id"]
            original = client.call("operation_get", {"operation_id": sleep_id}).structured
            original_op = original.get("operation") or {}
        if original_op.get("state") != "UNKNOWN":
            refuse("controller restart did not leave an UNKNOWN original")
        report["unknown_operation_id"] = original_op["operation_id"]
        report["unknown_error_class"] = original_op.get("error_class")
        report["checks"]["unknown_produced"] = "PASS"
        if (original_op.get("next_action") or {}).get("kind") != "INSPECT_RECOVERY":
            refuse("unreleased UNKNOWN did not ask to inspect recovery")
        report["checks"]["unreleased_inspect_recovery"] = "PASS"

        inspect = call_ok(client, "operation_recover", {
            "operation_id": original_op["operation_id"],
            "mode": "inspect",
        })
        protection = ((inspect.get("diagnosis") or inspect.get("recovery_navigation") or {})
                      .get("claim_protection"))
        report["inspect_protection_before"] = protection

        expect_blocker(client, "box_exec", {
            "box_id": box_id,
            "argv": ["/bin/true"],
            "idempotency_key": "unknown-unlock-blocked-exec-" + run,
        })
        report["checks"]["blocked_before_unlock"] = "PASS"

        unlocked = call_ok(client, "operation_recover", {
            "operation_id": original_op["operation_id"],
            "mode": "unlock",
            "idempotency_key": "unknown-unlock-mcp-unlock-" + run,
        })
        diagnosis = unlocked.get("diagnosis") or {}
        if diagnosis.get("claim_protection") != "REVIEWED_RELEASED" or diagnosis.get("disposition") != "UNKNOWN_UNLOCKED":
            refuse("unlock reply did not retire protection")
        report["unlock_operation_id"] = unlocked.get("operation_id")
        inspect_after = call_ok(client, "operation_recover", {
            "operation_id": original_op["operation_id"],
            "mode": "inspect",
        })
        after_diag = inspect_after.get("diagnosis") or {}
        if after_diag.get("claim_protection") != "REVIEWED_RELEASED" or after_diag.get("disposition") != "NOT_REQUIRED":
            refuse("inspect after unlock still required recovery")
        report["checks"]["inspect_after_unlock"] = "PASS"
        after = client.call("operation_get", {"operation_id": original_op["operation_id"]}).structured
        after_op = after.get("operation") or {}
        if after_op.get("state") != "UNKNOWN":
            refuse("unlock settled the original UNKNOWN")
        report["checks"]["original_stays_unknown"] = "PASS"
        require_released_history(client, original_op["operation_id"], "MCP unlock")
        report["checks"]["mcp_list_get_released"] = "PASS"

        follow = call_ok(client, "box_exec", {
            "box_id": box_id,
            "argv": ["/bin/true"],
            "idempotency_key": "unknown-unlock-after-exec-" + run,
        })
        follow = wait_operation(client, follow["operation_id"], 60)
        require_succeeded(follow, "follow-up exec after unlock")
        report["checks"]["followup_after_unlock"] = "PASS"

        replay = call_ok(client, "box_exec", {
            "box_id": box_id,
            "argv": ["/bin/sleep", "90"],
            "timeout_ms": 120000,
            "idempotency_key": "unknown-unlock-inner-sleep-" + run,
        })
        replay_op = replay.get("operation") or replay
        if replay_op.get("operation_id") != original_op["operation_id"] or replay_op.get("state") != "UNKNOWN":
            refuse("same-key replay did not return the original UNKNOWN")
        require_released_history(client, original_op["operation_id"], "MCP replay", replay=replay)
        report["checks"]["same_key_replay"] = "PASS"

        after_native = native_box(args.box_name, args.project)
        if after_native.get("name") != before_native.get("name"):
            refuse("unlock changed native box identity")
        report["native_after_unlock"] = {
            "name": after_native.get("name"),
            "status": after_native.get("status"),
        }
        report["checks"]["incus_identity_preserved"] = "PASS"

        ready = call_ok(client, "box_wait_ready", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-inner-ready-after-" + run,
        })
        ready = wait_operation(client, ready["operation_id"], 120)
        require_succeeded(ready, "wait_ready after unlock")
        report["checks"]["wait_ready_after_unlock"] = "PASS"

        started = call_ok(client, "box_exec", {
            "box_id": box_id,
            "argv": ["/bin/sleep", "90"],
            "timeout_ms": 120000,
            "idempotency_key": "unknown-unlock-inner-sleep-cli-" + run,
        })
        cli_sleep_id = started["operation_id"]
        deadline = time.monotonic() + 30
        sleep_state = started.get("state")
        while time.monotonic() < deadline and sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
            observed = client.call("operation_get", {"operation_id": cli_sleep_id}).structured
            sleep_state = (observed.get("operation") or {}).get("state")
            if sleep_state in ("SUCCEEDED", "FAILED", "UNKNOWN"):
                refuse("CLI sleep exec finished before controller interrupt")
            time.sleep(0.3)
        if sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
            refuse("CLI sleep exec never reached an in-flight state")

    subprocess.check_call(["systemctl", "restart", "boxweave.service"])
    wait_service()
    time.sleep(1)

    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        cli_original = wait_operation(client, cli_sleep_id, 30)
        cli_op = cli_original.get("operation") or {}
        if cli_op.get("state") != "UNKNOWN":
            found = find_unknown(client, box_id)
            cli_sleep_id = found["operation_id"]
            cli_original = client.call("operation_get", {"operation_id": cli_sleep_id}).structured
            cli_op = cli_original.get("operation") or {}
        if cli_op.get("state") != "UNKNOWN":
            refuse("second controller restart did not leave an UNKNOWN original")
        report["cli_unknown_operation_id"] = cli_op["operation_id"]
        expect_blocker(client, "box_stop", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-blocked-stop-" + run,
        })
        report["checks"]["blocked_before_cli_unlock"] = "PASS"

    cli = subprocess.run(
        ["/usr/local/bin/boxweave", "recover", "-project", args.project,
         "-action", "unlock", "-operation", cli_op["operation_id"],
         "-recovery-key", "unknown-unlock-cli-unlock-" + run, "-approve-local"],
        check=False, text=True, capture_output=True, timeout=30)
    if cli.returncode != 0:
        refuse("CLI unlock failed: " + (cli.stderr or cli.stdout)[:500])
    cli_receipt = json.loads(cli.stdout)
    if cli_receipt.get("disposition") != "UNKNOWN_UNLOCKED":
        refuse("CLI unlock did not record UNKNOWN_UNLOCKED")
    report["cli_unlock_operation_id"] = (cli_receipt.get("operation") or {}).get("operation_id")
    report["checks"]["cli_unlock"] = "PASS"

    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        after_cli = client.call("operation_get", {"operation_id": cli_op["operation_id"]}).structured
        if (after_cli.get("operation") or {}).get("state") != "UNKNOWN":
            refuse("CLI unlock settled the original UNKNOWN")
        report["checks"]["cli_original_stays_unknown"] = "PASS"
        require_released_history(client, cli_op["operation_id"], "CLI unlock")
        report["checks"]["cli_list_get_released"] = "PASS"
        follow = call_ok(client, "box_exec", {
            "box_id": box_id,
            "argv": ["/bin/true"],
            "idempotency_key": "unknown-unlock-after-cli-exec-" + run,
        })
        follow = wait_operation(client, follow["operation_id"], 60)
        require_succeeded(follow, "follow-up exec after CLI unlock")
        report["checks"]["followup_after_cli_unlock"] = "PASS"

        extra = call_ok(client, "box_create", {
            "name": args.box_name + "-after",
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 2,
            "internet": True,
            "idempotency_key": "unknown-unlock-inner-create-after-" + run,
        })
        extra = wait_operation(client, extra["operation_id"], 120)
        extra_op = require_succeeded(extra, "create after unlock")
        extra_id = extra_op.get("box_uuid") or extra_op.get("box_id")
        report["create_after_unlock_id"] = extra_id
        report["checks"]["create_after_unlock"] = "PASS"

        doctor = subprocess.run(
            ["/usr/local/bin/boxweave", "doctor", "-project", args.project],
            check=False, text=True, capture_output=True, timeout=60)
        if doctor.returncode != 0:
            refuse("doctor failed after unlock: " + (doctor.stderr or doctor.stdout)[:500])
        doctor_json = json.loads(doctor.stdout)
        if doctor_json.get("ready") is not True:
            refuse("doctor was not ready after unlock")
        report["checks"]["doctor_after_unlock"] = "PASS"

        stopped = call_ok(client, "box_stop", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-inner-stop-" + run,
        })
        stopped = wait_operation(client, stopped["operation_id"], 120)
        require_succeeded(stopped, "stop after unlock")
        report["checks"]["stop_after_unlock"] = "PASS"

        deleted = call_ok(client, "box_delete", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-inner-delete-" + run,
        })
        deleted = wait_operation(client, deleted["operation_id"], 120)
        require_succeeded(deleted, "delete after unlock")
        report["checks"]["delete_after_unlock"] = "PASS"

        extra_stopped = call_ok(client, "box_stop", {
            "box_id": extra_id,
            "idempotency_key": "unknown-unlock-inner-stop-after-" + run,
        })
        extra_stopped = wait_operation(client, extra_stopped["operation_id"], 120)
        require_succeeded(extra_stopped, "stop extra box after unlock")
        extra_deleted = call_ok(client, "box_delete", {
            "box_id": extra_id,
            "idempotency_key": "unknown-unlock-inner-delete-after-" + run,
        })
        extra_deleted = wait_operation(client, extra_deleted["operation_id"], 120)
        require_succeeded(extra_deleted, "delete extra box after unlock")
        report["checks"]["cleanup_after_unlock"] = "PASS"

    if not args.uninstall_wrapper.is_absolute() or not args.uninstall_wrapper.is_file():
        refuse("matching uninstall wrapper missing")
    plan = subprocess.run(
        ["sh", str(args.uninstall_wrapper), "--scoped", "--plan", "--project", args.project, "--details"],
        check=False, text=True, capture_output=True, timeout=120)
    if plan.returncode != 0:
        refuse("uninstall plan still blocked after unlock: " + (plan.stderr or plan.stdout)[:800])
    plan_json = json.loads(plan.stdout)
    if plan_json.get("ready") is not True:
        refuse("uninstall plan not ready after unlock: " + json.dumps(plan_json.get("blockers") or []))
    sqlite = plan_json.get("sqlite") or {}
    if sqlite.get("unresolved_operations") not in (0, None):
        refuse("uninstall still counted unlocked UNKNOWN as unresolved")
    report["checks"]["uninstall_plan_after_unlock"] = "PASS"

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
    except (MCPError, OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as exc:
        message = str(exc)
        print("ERROR: UNKNOWN unlock acceptance failed", file=sys.stderr)
        if "token" not in message.lower():
            print(message, file=sys.stderr)
        sys.exit(2)
