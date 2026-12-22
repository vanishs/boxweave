#!/usr/bin/env python3
"""Installed UNKNOWN unlock checks for Artifact and file-transfer history.

Produces UNKNOWN by interrupting an in-flight Artifact chunk and an in-flight
file-transfer chunk, then leaving the private stage bytes unverified so
startup recovery cannot settle the original. Unlock then treats those
objects as history. Never prints a token, never continues the unverified
object, and never rewrites the original UNKNOWN.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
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
from mcp_testkit import LoopbackMCP, MCPError, MCPToolError, token_from_receipt, token_receipt_id

STATE = Path("/var/lib/boxweave/state")
LEDGER = STATE / "ledger.sqlite"
ARTIFACT_STAGE = STATE / "ledger.sqlite.artifact-stage"
FILE_STAGE = STATE / "ledger.sqlite.file-stage"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def b64(data):
    return base64.b64encode(data).decode("ascii")


def reserved(client, kind):
    status = call_ok(client, "host_status", {})
    payload = status.get("host_status") or status
    stage = ((payload.get("stage_capacity") or {}).get(kind) or {})
    return int(stage.get("reserved_objects") or 0), int(stage.get("reserved_bytes") or 0)


def expect_refused(client, name, arguments, label):
    try:
        client.call(name, arguments)
    except MCPToolError:
        return
    refuse(label + " was admitted")


def controller_pid():
    pid = subprocess.check_output(
        ["systemctl", "show", "-p", "MainPID", "--value", "boxweave.service"],
        timeout=10,
        text=True,
    ).strip()
    if not pid.isdigit() or int(pid) <= 1:
        refuse("BoxWeave MainPID unavailable")
    return int(pid)


def process_state(pid):
    status = Path("/proc/%d/status" % pid).read_text(encoding="utf-8")
    for line in status.splitlines():
        if line.startswith("State:"):
            return line.split(":", 1)[1].strip()
    refuse("BoxWeave process state unavailable")


def freeze_controller():
    pid = controller_pid()
    os.kill(pid, signal.SIGSTOP)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = process_state(pid)
        if state.startswith("T"):
            return pid
        time.sleep(0.05)
    refuse("BoxWeave process did not stop")


def interrupt_controller():
    pid = controller_pid()
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if not Path("/proc/%d" % pid).exists():
            break
        time.sleep(0.05)
    subprocess.check_call(["systemctl", "start", "boxweave.service"])
    wait_service()
    time.sleep(1)


def leave_unverified_range(path, offset, size):
    stage = Path(path)
    if not stage.is_file():
        refuse("private stage missing")
    target = offset + size
    with stage.open("r+b") as handle:
        handle.seek(0, os.SEEK_END)
        current = handle.tell()
        if current < target:
            handle.truncate(target)
        handle.seek(offset)
        handle.write(b"\xff" * size)
        handle.flush()
        os.fsync(handle.fileno())


def transfer_stage_path(transfer_id):
    connection = sqlite3.connect("file:%s?mode=ro" % LEDGER, uri=True, timeout=5)
    try:
        row = connection.execute(
            "SELECT stage_id FROM file_transfers WHERE begin_operation_id=?",
            (transfer_id,),
        ).fetchone()
    finally:
        connection.close()
    if not row or not row[0]:
        refuse("transfer stage id missing")
    return FILE_STAGE / row[0]


def frozen_operation_state(operation_id):
    connection = sqlite3.connect("file:%s?mode=ro" % LEDGER, uri=True, timeout=5)
    try:
        row = connection.execute("SELECT state FROM operations WHERE id=?", (operation_id,)).fetchone()
    finally:
        connection.close()
    if not row:
        refuse("frozen original missing")
    return row[0]


def wait_inflight(client, operation_id, label):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        observed = client.call("operation_get", {"operation_id": operation_id}).structured
        state = (observed.get("operation") or {}).get("state")
        if state in ("RUNNING", "DISPATCHING", "VERIFYING"):
            return state
        if state in ("SUCCEEDED", "FAILED", "UNKNOWN"):
            refuse(label + " finished before controller interrupt as " + str(state))
    refuse(label + " never reached an in-flight state")


def freeze_inflight(operation_id, label):
    freeze_controller()
    frozen = frozen_operation_state(operation_id)
    if frozen not in ("RUNNING", "DISPATCHING", "VERIFYING"):
        interrupt_controller()
        refuse(label + " settled before freeze as " + str(frozen))
    return frozen


def interrupt_unverified_range(path, offset, size):
    leave_unverified_range(path, offset, size)
    interrupt_controller()


def unknown_original(client, operation_id, label):
    observed = wait_operation(client, operation_id, 30)
    op = observed.get("operation") or {}
    if op.get("state") != "UNKNOWN":
        refuse(label + " did not leave UNKNOWN: " + str(op.get("state")))
    return op


def unlock_history(client, original, key, label):
    inspect = inspect_original(client, original["operation_id"])
    diagnosis = inspect.get("diagnosis") or inspect.get("recovery_navigation") or {}
    if diagnosis.get("claim_protection") != "RETAINED":
        refuse(label + " inspect before unlock was not RETAINED")
    unlocked = call_ok(client, "operation_recover", {
        "operation_id": original["operation_id"],
        "mode": "unlock",
        "idempotency_key": key,
    })
    reply = unlocked.get("diagnosis") or {}
    if reply.get("disposition") != "UNKNOWN_UNLOCKED":
        refuse(label + " unlock did not retire protection")
    got = call_ok(client, "operation_get", {"operation_id": original["operation_id"]})
    if (got.get("operation") or {}).get("state") != "UNKNOWN":
        refuse(label + " unlock settled the original UNKNOWN")
    if ((got.get("operation") or {}).get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(label + " operation_get still asked for host-local review")
    return unlocked


def produce_artifact_unknown(token, run):
    chunk = 1024 * 1024
    data = b"a" * (chunk * 2)
    first, tail = data[:chunk], data[chunk:]
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        begin = wait_operation(client, call_ok(client, "artifact_apply", {
            "action": "begin",
            "kind": "file",
            "size": len(data),
            "sha256": digest(data),
            "chunk_bytes": chunk,
            "idempotency_key": "unknown-unlock-art-begin-" + run,
        })["operation_id"], 60)
        begin_op = require_succeeded(begin, "artifact begin")
        artifact_id = begin_op.get("artifact_id") or begin_op.get("operation_id")
        first_chunk = wait_operation(client, call_ok(client, "artifact_apply", {
            "action": "chunk",
            "artifact_id": artifact_id,
            "offset": 0,
            "size": chunk,
            "sha256": digest(first),
            "content_base64": b64(first),
            "idempotency_key": "unknown-unlock-art-first-" + run,
        })["operation_id"], 120)
        require_succeeded(first_chunk, "artifact first chunk")
        pending = call_ok(client, "artifact_apply", {
            "action": "chunk",
            "artifact_id": artifact_id,
            "offset": chunk,
            "size": chunk,
            "sha256": digest(tail),
            "content_base64": b64(tail),
            "idempotency_key": "unknown-unlock-art-tail-" + run,
        })
        pending_id = pending["operation_id"]
        wait_inflight(client, pending_id, "artifact tail chunk")
    freeze_inflight(pending_id, "artifact tail chunk")
    interrupt_unverified_range(ARTIFACT_STAGE / artifact_id, chunk, chunk)
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        original = unknown_original(client, pending_id, "artifact tail chunk")
        return artifact_id, original, tail, chunk


def restart_after_abort(token, original_id, label):
    subprocess.check_call(["systemctl", "restart", "boxweave.service"])
    wait_service()
    time.sleep(1)
    if subprocess.run(["systemctl", "is-active", "--quiet", "boxweave.service"], check=False).returncode != 0:
        refuse(label + " controller did not stay active after leftover abort")
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        orig = call_ok(client, "operation_get", {"operation_id": original_id})
        if (orig.get("operation") or {}).get("state") != "UNKNOWN":
            refuse(label + " restart rewrote the original UNKNOWN")
        return client.call("host_status", {}).structured


def produce_transfer_unknown(token, box_id, run):
    chunk = 1024 * 1024
    data = b"r" * (chunk * 2)
    first, tail = data[:chunk], data[chunk:]
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        begin = wait_operation(client, call_ok(client, "box_file_transfer", {
            "mode": "begin",
            "destination": {"box_id": box_id, "path": "/root/unlock-xfer.bin"},
            "size": len(data),
            "sha256": digest(data),
            "chunk_bytes": chunk,
            "idempotency_key": "unknown-unlock-xfer-begin-" + run,
        })["operation_id"], 60)
        begin_op = require_succeeded(begin, "transfer begin")
        transfer_id = begin_op.get("operation_id")
        first_chunk = wait_operation(client, call_ok(client, "box_file_transfer", {
            "mode": "chunk",
            "transfer_id": transfer_id,
            "offset": 0,
            "sha256": digest(first),
            "content_base64": b64(first),
            "idempotency_key": "unknown-unlock-xfer-first-" + run,
        })["operation_id"], 60)
        require_succeeded(first_chunk, "transfer first chunk")
        pending = call_ok(client, "box_file_transfer", {
            "mode": "chunk",
            "transfer_id": transfer_id,
            "offset": chunk,
            "sha256": digest(tail),
            "content_base64": b64(tail),
            "idempotency_key": "unknown-unlock-xfer-tail-" + run,
        })
        pending_id = pending["operation_id"]
        wait_inflight(client, pending_id, "transfer tail chunk")
    freeze_inflight(pending_id, "transfer tail chunk")
    interrupt_unverified_range(transfer_stage_path(transfer_id), chunk, len(tail))
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        original = unknown_original(client, pending_id, "transfer tail chunk")
        return transfer_id, original, tail, chunk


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
        "scope": "UNKNOWN_UNLOCK_RESOURCE",
        "commit": args.expect_commit,
        "token_id": token_id,
        "project": args.project,
        "run_id": run,
        "checks": {},
    }

    artifact_id, art_original, art_tail, art_chunk = produce_artifact_unknown(token, run)
    report["artifact_id"] = artifact_id
    report["artifact_unknown_operation_id"] = art_original["operation_id"]
    report["checks"]["artifact_unknown_produced"] = "PASS"
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        before_n, before_b = reserved(client, "artifacts")
        if before_n < 1:
            refuse("unreleased UNKNOWN artifact was not reserved")
        expect_refused(client, "artifact_apply", {
            "action": "chunk",
            "artifact_id": artifact_id,
            "offset": art_chunk,
            "size": art_chunk,
            "sha256": digest(art_tail),
            "content_base64": b64(art_tail),
            "idempotency_key": "unknown-unlock-art-continue-before-" + run,
        }, "unreleased UNKNOWN artifact continue")
        expect_refused(client, "artifact_apply", {
            "action": "abort",
            "artifact_id": artifact_id,
            "idempotency_key": "unknown-unlock-art-abort-before-" + run,
        }, "unreleased UNKNOWN artifact abort")
        report["checks"]["artifact_blocked_before_unlock"] = "PASS"
        unlocked = unlock_history(client, art_original, "unknown-unlock-art-unlock-" + run, "artifact")
        report["artifact_unlock_operation_id"] = unlocked.get("operation_id")
        after_n, after_b = reserved(client, "artifacts")
        if after_n != 0 or after_b != 0:
            refuse("unlocked UNKNOWN artifact still reserved: %s/%s" % (after_n, after_b))
        expect_refused(client, "artifact_apply", {
            "action": "chunk",
            "artifact_id": artifact_id,
            "offset": art_chunk,
            "size": art_chunk,
            "sha256": digest(art_tail),
            "content_base64": b64(art_tail),
            "idempotency_key": "unknown-unlock-art-continue-after-" + run,
        }, "unlocked UNKNOWN artifact continue")
        abort = wait_operation(client, call_ok(client, "artifact_apply", {
            "action": "abort",
            "artifact_id": artifact_id,
            "idempotency_key": "unknown-unlock-art-abort-after-" + run,
        })["operation_id"], 60)
        require_succeeded(abort, "artifact abort after unlock")
        orig = call_ok(client, "operation_get", {"operation_id": art_original["operation_id"]})
        if (orig.get("operation") or {}).get("state") != "UNKNOWN":
            refuse("artifact abort rewrote the original UNKNOWN")
        report["checks"]["artifact_history_after_unlock"] = "PASS"
        restart_after_abort(token, art_original["operation_id"], "artifact")
        report["checks"]["artifact_restart_after_abort"] = "PASS"

    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        box_id = create_ready_box(client, "unlock-resource", "unknown-unlock-resource-create-" + run)
        report["box_id"] = box_id
    transfer_id, xfer_original, xfer_tail, xfer_chunk = produce_transfer_unknown(token, box_id, run)
    report["transfer_id"] = transfer_id
    report["transfer_unknown_operation_id"] = xfer_original["operation_id"]
    report["checks"]["transfer_unknown_produced"] = "PASS"
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        before_n, before_b = reserved(client, "file_transfers")
        if before_n < 1:
            refuse("unreleased UNKNOWN transfer was not reserved")
        expect_refused(client, "box_file_transfer", {
            "mode": "chunk",
            "transfer_id": transfer_id,
            "offset": xfer_chunk,
            "sha256": digest(xfer_tail),
            "content_base64": b64(xfer_tail),
            "idempotency_key": "unknown-unlock-xfer-continue-before-" + run,
        }, "unreleased UNKNOWN transfer continue")
        expect_refused(client, "box_file_transfer", {
            "mode": "abort",
            "transfer_id": transfer_id,
            "idempotency_key": "unknown-unlock-xfer-abort-before-" + run,
        }, "unreleased UNKNOWN transfer abort")
        report["checks"]["transfer_blocked_before_unlock"] = "PASS"
        unlocked = unlock_history(client, xfer_original, "unknown-unlock-xfer-unlock-" + run, "transfer")
        report["transfer_unlock_operation_id"] = unlocked.get("operation_id")
        after_n, after_b = reserved(client, "file_transfers")
        if after_n != 0 or after_b != 0:
            refuse("unlocked UNKNOWN transfer still reserved: %s/%s" % (after_n, after_b))
        expect_refused(client, "box_file_transfer", {
            "mode": "chunk",
            "transfer_id": transfer_id,
            "offset": xfer_chunk,
            "sha256": digest(xfer_tail),
            "content_base64": b64(xfer_tail),
            "idempotency_key": "unknown-unlock-xfer-continue-after-" + run,
        }, "unlocked UNKNOWN transfer continue")
        abort = wait_operation(client, call_ok(client, "box_file_transfer", {
            "mode": "abort",
            "transfer_id": transfer_id,
            "idempotency_key": "unknown-unlock-xfer-abort-after-" + run,
        })["operation_id"], 60)
        require_succeeded(abort, "transfer abort after unlock")
        orig = call_ok(client, "operation_get", {"operation_id": xfer_original["operation_id"]})
        if (orig.get("operation") or {}).get("state") != "UNKNOWN":
            refuse("transfer abort rewrote the original UNKNOWN")
        report["checks"]["transfer_history_after_unlock"] = "PASS"
        restart_after_abort(token, xfer_original["operation_id"], "transfer")
        report["checks"]["transfer_restart_after_abort"] = "PASS"
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        cleanup_box(client, box_id, "unknown-unlock-resource-cleanup-" + run)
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
            if pid > 1 and Path("/proc/%d" % pid).exists() and process_state(pid).startswith("T"):
                os.kill(pid, signal.SIGKILL)
            if subprocess.run(["systemctl", "is-active", "--quiet", "boxweave.service"], check=False).returncode != 0:
                subprocess.check_call(["systemctl", "start", "boxweave.service"])
                wait_service()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        message = str(exc)
        print("ERROR: UNKNOWN unlock resource acceptance failed", file=sys.stderr)
        if "token" not in message.lower():
            print(message, file=sys.stderr)
        sys.exit(2)
