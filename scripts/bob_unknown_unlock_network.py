#!/usr/bin/env python3
"""Installed UNKNOWN unlock checks for Peer and endpoint-forward history.

Produces UNKNOWN by freezing the controller during an in-flight peer grant
and an in-flight TCP forward, then unlocks those originals. Unlock does not
rewrite leftover network rows; later work must treat them as history. Never
prints a token and never settles UNKNOWN as part of unlock.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time

from bob_unknown_unlock_nested import (
    call_ok,
    cleanup_box,
    create_ready_box,
    inspect_original,
    refuse,
    require_succeeded,
    wait_operation,
    wait_service,
)
from bob_unknown_unlock_resource import (
    freeze_inflight,
    interrupt_controller,
    unlock_history,
)
from mcp_testkit import LoopbackMCP, MCPError, MCPToolError, token_from_receipt, token_receipt_id

LEDGER = Path("/var/lib/boxweave/state/ledger.sqlite")


def leftover_rows(kind, operation_id):
    connection = sqlite3.connect("file:%s?mode=ro" % LEDGER, uri=True, timeout=5)
    try:
        if kind == "peer":
            rows = connection.execute(
                "SELECT status FROM peer_grants WHERE operation_id=?",
                (operation_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT state FROM forward_claims WHERE operation_id=?",
                (operation_id,),
            ).fetchall()
    finally:
        connection.close()
    return [row[0] for row in rows]


def produce_unknown(token, admit, label):
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        pending = admit(client)
        pending_id = pending["operation_id"]
    freeze_inflight(pending_id, label)
    interrupt_controller()
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        observed = wait_operation(client, pending_id, 60)
        op = observed.get("operation") or {}
        if op.get("state") != "UNKNOWN":
            refuse(label + " did not leave UNKNOWN: " + str(op.get("state")))
        return op


def expect_blocked(client, name, arguments, label):
    try:
        client.call(name, arguments)
    except MCPToolError as exc:
        code = (exc.diagnostic or {}).get("code")
        if code != "UNKNOWN_BLOCKER":
            refuse(label + " expected UNKNOWN_BLOCKER, got " + str(code or exc))
        return
    refuse(label + " was admitted before unlock")


def activity_clear(client, operation_id, reason, label):
    cursor = ""
    while True:
        arguments = {"view": "issues", "limit": 50}
        if cursor:
            arguments["cursor"] = cursor
        issues = client.call("box_activity_get", arguments).structured
        page = issues.get("activity") or issues
        for item in page.get("issues") or []:
            if item.get("operation_id") == operation_id and item.get("reason") == reason:
                refuse(label + " unlocked leftover still listed as a live issue")
        cursor = page.get("next_cursor") or ""
        if not cursor:
            break
    got = call_ok(client, "operation_get", {"operation_id": operation_id})
    if (got.get("operation") or {}).get("state") != "UNKNOWN":
        refuse(label + " original left UNKNOWN")
    if ((got.get("operation") or {}).get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(label + " operation_get still asked for host-local review")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-installed-lab", action="store_true", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--expect-commit", required=True)
    parser.add_argument("--project", default="user-1001")
    parser.add_argument("--run-id", default="r4")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        refuse("root required")
    if not args.receipt.is_absolute() or not args.report.is_absolute():
        refuse("canonical absolute receipt and report paths required")
    if args.report.exists():
        refuse("report path already exists")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], timeout=30))
    if info.get("commit") != args.expect_commit or info.get("state_schema") != 10:
        refuse("installed candidate identity differs")
    token_id = token_receipt_id(args.receipt)
    token = token_from_receipt(args.receipt)
    run = args.run_id
    report = {
        "scope": "UNKNOWN_UNLOCK_NETWORK",
        "commit": args.expect_commit,
        "token_id": token_id,
        "project": args.project,
        "run_id": run,
        "checks": {},
    }

    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        source_id = create_ready_box(client, "unlock-peer-a", "unknown-unlock-peer-a-" + run)
        target_id = create_ready_box(client, "unlock-peer-b", "unknown-unlock-peer-b-" + run)
        report["peer_source_id"] = source_id
        report["peer_target_id"] = target_id

    peer_original = produce_unknown(
        token,
        lambda client: call_ok(client, "box_peer_set", {
            "source_box_id": source_id,
            "target_box_id": target_id,
            "allow": True,
            "idempotency_key": "unknown-unlock-peer-grant-" + run,
        }),
        "peer grant",
    )
    report["peer_unknown_operation_id"] = peer_original["operation_id"]
    report["peer_leftover_before_unlock"] = leftover_rows("peer", peer_original["operation_id"])
    report["checks"]["peer_unknown_produced"] = "PASS"
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        inspect = inspect_original(client, peer_original["operation_id"])
        diagnosis = inspect.get("diagnosis") or inspect.get("recovery_navigation") or {}
        if diagnosis.get("claim_protection") != "RETAINED":
            refuse("peer inspect before unlock was not RETAINED")
        expect_blocked(client, "box_stop", {
            "box_id": source_id,
            "idempotency_key": "unknown-unlock-peer-stop-before-" + run,
        }, "unreleased UNKNOWN peer stop")
        report["checks"]["peer_blocked_before_unlock"] = "PASS"
        unlocked = unlock_history(client, peer_original, "unknown-unlock-peer-unlock-" + run, "peer")
        report["peer_unlock_operation_id"] = unlocked.get("operation_id")
        activity_clear(client, peer_original["operation_id"], "PEER_LEDGER_UNRESOLVED", "peer")
        leftover = leftover_rows("peer", peer_original["operation_id"])
        report["peer_leftover_after_unlock"] = leftover
        if leftover and leftover not in (["UNKNOWN"], ["PENDING"]):
            refuse("peer leftover after unlock was not historical UNKNOWN/PENDING: " + str(leftover))
        stopped = wait_operation(client, call_ok(client, "box_stop", {
            "box_id": source_id,
            "idempotency_key": "unknown-unlock-peer-stop-after-" + run,
        })["operation_id"], 120)
        require_succeeded(stopped, "peer source stop after unlock")
        report["checks"]["peer_history_after_unlock"] = "PASS"
        started = wait_operation(client, call_ok(client, "box_start", {
            "box_id": source_id,
            "idempotency_key": "unknown-unlock-peer-start-after-" + run,
        })["operation_id"], 120)
        require_succeeded(started, "peer source start after unlock")

    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        box_id = create_ready_box(client, "unlock-forward", "unknown-unlock-forward-create-" + run)
        report["forward_box_id"] = box_id

    forward_original = produce_unknown(
        token,
        lambda client: call_ok(client, "endpoint_forward_create", {
            "box_id": box_id,
            "endpoints": {
                "listen": {"type": "tcp", "port": 18080},
                "connect": {"type": "tcp", "port": 18080},
            },
            "idempotency_key": "unknown-unlock-forward-publish-" + run,
        }),
        "forward create",
    )
    report["forward_unknown_operation_id"] = forward_original["operation_id"]
    report["forward_leftover_before_unlock"] = leftover_rows("forward", forward_original["operation_id"])
    report["checks"]["forward_unknown_produced"] = "PASS"
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        inspect = inspect_original(client, forward_original["operation_id"])
        diagnosis = inspect.get("diagnosis") or inspect.get("recovery_navigation") or {}
        if diagnosis.get("claim_protection") != "RETAINED":
            refuse("forward inspect before unlock was not RETAINED")
        expect_blocked(client, "box_stop", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-forward-stop-before-" + run,
        }, "unreleased UNKNOWN forward stop")
        report["checks"]["forward_blocked_before_unlock"] = "PASS"
        unlocked = unlock_history(client, forward_original, "unknown-unlock-forward-unlock-" + run, "forward")
        report["forward_unlock_operation_id"] = unlocked.get("operation_id")
        activity_clear(client, forward_original["operation_id"], "FORWARD_DEPENDENCY", "forward")
        leftover = leftover_rows("forward", forward_original["operation_id"])
        report["forward_leftover_after_unlock"] = leftover
        if leftover and leftover not in (["UNKNOWN"], ["PENDING"]):
            refuse("forward leftover after unlock was not historical UNKNOWN/PENDING: " + str(leftover))
        stopped = wait_operation(client, call_ok(client, "box_stop", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-forward-stop-after-" + run,
        })["operation_id"], 120)
        require_succeeded(stopped, "forward box stop after unlock")
        report["checks"]["forward_history_after_unlock"] = "PASS"
        cleanup_box(client, box_id, "unknown-unlock-forward-cleanup-" + run)
        cleanup_box(client, source_id, "unknown-unlock-peer-a-cleanup-" + run)
        cleanup_box(client, target_id, "unknown-unlock-peer-b-cleanup-" + run)
        report["checks"]["cleanup"] = "PASS"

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
    except (MCPError, OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError, sqlite3.Error) as exc:
        try:
            pid = int(subprocess.check_output(
                ["systemctl", "show", "-p", "MainPID", "--value", "boxweave.service"],
                timeout=10,
                text=True,
            ).strip() or "0")
            if pid > 1 and Path("/proc/%d" % pid).exists():
                status = Path("/proc/%d/status" % pid).read_text(encoding="utf-8")
                if "State:\tT" in status or "State: T" in status:
                    os.kill(pid, signal.SIGKILL)
            if subprocess.run(["systemctl", "is-active", "--quiet", "boxweave.service"], check=False).returncode != 0:
                subprocess.check_call(["systemctl", "start", "boxweave.service"])
                wait_service()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        message = str(exc)
        print("ERROR: UNKNOWN unlock network acceptance failed", file=sys.stderr)
        if "token" not in message.lower():
            print(message, file=sys.stderr)
        diagnostic = getattr(exc, "diagnostic", None)
        if isinstance(diagnostic, dict) and diagnostic.get("code"):
            print("diagnostic_code=" + str(diagnostic.get("code")), file=sys.stderr)
        sys.exit(2)
