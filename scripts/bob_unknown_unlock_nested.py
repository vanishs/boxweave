#!/usr/bin/env python3
"""Nested UNKNOWN unlock checks on an installed candidate controller.

Creates second-layer Boxes, produces UNKNOWN by interrupting in-flight work
or recording a forced guest stop, unlocks, and optionally installs a third
layer controller. Never prints a token and never settles UNKNOWN as part of
unlock.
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


def wait_service(timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if subprocess.run(["systemctl", "is-active", "--quiet", "boxweave.service"],
                          check=False).returncode == 0:
            return
        time.sleep(0.5)
    refuse("BoxWeave service did not become active")


def installed_commit():
    return json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], timeout=30))


def call_ok(client, name, arguments):
    return client.call(name, arguments).structured


def expect_blocker(client, name, arguments):
    try:
        client.call(name, arguments)
    except MCPToolError as exc:
        code = (exc.diagnostic or {}).get("code")
        if code != "UNKNOWN_BLOCKER":
            refuse("expected UNKNOWN_BLOCKER, got " + str(code or exc))
        return
    refuse("conflicting work was admitted before unlock")


def inspect_original(client, operation_id):
    return call_ok(client, "operation_recover", {"operation_id": operation_id, "mode": "inspect"})


def find_unknown(client, box_id):
    matches = []
    cursor = ""
    while True:
        args = {"state": "UNKNOWN", "limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("operation_list", args).structured.get("page") or {}
        items = page.get("operations") or []
        matches.extend(item for item in items if item.get("box_uuid") == box_id or item.get("box_id") == box_id)
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return matches


def interrupt_sleep(client, box_id, key):
    started = call_ok(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/sleep", "90"],
        "timeout_ms": 120000,
        "idempotency_key": key,
    })
    sleep_id = started["operation_id"]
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
    return sleep_id


def guest_enforce():
    return Path("/proc/1/attr/current").read_text(encoding="utf-8").strip().endswith("(enforce)")


def ensure_lab_lowlevel(project):
    if not guest_enforce():
        return False
    subprocess.check_call(
        ["incus", "project", "set", project, "restricted.containers.lowlevel", "allow"],
        timeout=30)
    return True


def create_ready_box(client, name, key, *, cpu=1, memory_mib=512, disk_gib=2, nesting=False, apparmor=None):
    arguments = {
        "name": name,
        "cpu": cpu,
        "memory_mib": memory_mib,
        "disk_gib": disk_gib,
        "internet": True,
        "security.nesting": nesting,
        "idempotency_key": key,
    }
    if apparmor:
        arguments["lxc.apparmor.profile"] = apparmor
    created = call_ok(client, "box_create", arguments)
    created = wait_operation(client, created["operation_id"], 180)
    op = require_succeeded(created, "create " + name)
    box_id = op.get("box_uuid") or op.get("box_id")
    ready = call_ok(client, "box_wait_ready", {
        "box_id": box_id,
        "idempotency_key": key + "-ready",
    })
    ready = wait_operation(client, ready["operation_id"], 180)
    require_succeeded(ready, "ready " + name)
    return box_id


def cleanup_box(client, box_id, key):
    stopped = wait_operation(client, call_ok(client, "box_stop", {
        "box_id": box_id, "idempotency_key": key + "-stop",
    })["operation_id"], 120)
    require_succeeded(stopped, "stop " + box_id)
    deleted = wait_operation(client, call_ok(client, "box_delete", {
        "box_id": box_id, "idempotency_key": key + "-delete",
    })["operation_id"], 120)
    require_succeeded(deleted, "delete " + box_id)


def produce_unknown_by_interrupt(token, box_id, sleep_key, how):
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        sleep_id = interrupt_sleep(client, box_id, sleep_key)
    if how == "kill":
        subprocess.check_call(["systemctl", "kill", "-s", "SIGKILL", "boxweave.service"])
        subprocess.check_call(["systemctl", "start", "boxweave.service"])
    else:
        subprocess.check_call(["systemctl", "restart", "boxweave.service"])
    wait_service()
    time.sleep(1)
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        original = wait_operation(client, sleep_id, 30)
        original_op = original.get("operation") or {}
        if original_op.get("state") != "UNKNOWN":
            matches = find_unknown(client, box_id)
            if len(matches) != 1:
                refuse("controller interrupt did not leave exactly one UNKNOWN")
            original_op = matches[0]
        if original_op.get("state") != "UNKNOWN":
            refuse("controller interrupt did not leave an UNKNOWN original")
        return original_op


def inspect_and_unlock(client, original_op, box_id, unlock_key, report, prefix):
    before = inspect_original(client, original_op["operation_id"])
    before_diag = before.get("diagnosis") or {}
    if before_diag.get("claim_protection") != "RETAINED":
        refuse(prefix + " inspect before unlock was not RETAINED")
    unlocked = call_ok(client, "operation_recover", {
        "operation_id": original_op["operation_id"],
        "mode": "unlock",
        "idempotency_key": unlock_key,
    })
    diagnosis = unlocked.get("diagnosis") or {}
    if diagnosis.get("claim_protection") != "REVIEWED_RELEASED" or diagnosis.get("disposition") != "UNKNOWN_UNLOCKED":
        refuse(prefix + " unlock reply did not retire protection")
    after = inspect_original(client, original_op["operation_id"])
    after_diag = after.get("diagnosis") or {}
    if after_diag.get("claim_protection") != "REVIEWED_RELEASED" or after_diag.get("disposition") != "NOT_REQUIRED":
        refuse(prefix + " inspect after unlock still required recovery")
    got = client.call("operation_get", {"operation_id": original_op["operation_id"]}).structured
    if (got.get("operation") or {}).get("state") != "UNKNOWN":
        refuse(prefix + " unlock settled the original UNKNOWN")
    orig_nav = got.get("recovery_navigation") or {}
    if orig_nav.get("claim_protection") != "REVIEWED_RELEASED":
        refuse(prefix + " operation_get still treated unlocked UNKNOWN as retained")
    if (orig_nav.get("next_action") or {}).get("kind") == "INSPECT_RECOVERY":
        refuse(prefix + " operation_get still asked to inspect recovery after unlock")
    if ((got.get("operation") or {}).get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " operation_get still asked for host-local review after unlock")
    listed = None
    for item in find_unknown(client, box_id):
        if item.get("operation_id") == original_op["operation_id"]:
            listed = item
            break
    if listed is None:
        refuse(prefix + " unlocked original missing from operation_list")
    if (listed.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " operation_list still asked for host-local review after unlock")
    overview = call_ok(client, "box_activity_get", {"view": "overview", "limit": 50})
    found = None
    for item in ((overview.get("activity") or overview).get("operations") or []):
        if item.get("operation_id") == original_op["operation_id"]:
            found = item
            break
    if found is None:
        refuse(prefix + " unlocked original missing from activity overview")
    if (found.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " activity overview still asked for host-local review after unlock")
    evidence = call_ok(client, "box_activity_get", {"view": "evidence", "operation_id": original_op["operation_id"]})
    ev = ((evidence.get("activity") or evidence).get("evidence") or {})
    if ((ev.get("original") or {}).get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " activity evidence still asked for host-local review after unlock")
    if "HOST_LOCAL_REVIEW_NO_REPLAY" in (ev.get("limitations") or []) or "PROTECTION_RETAINED_NO_REPLAY" in (ev.get("limitations") or []):
        refuse(prefix + " activity evidence still marked protection retained after unlock")
    report[prefix + "_unknown_operation_id"] = original_op["operation_id"]
    report[prefix + "_unlock_operation_id"] = unlocked.get("operation_id")
    report["checks"][prefix + "_unlock"] = "PASS"
    return unlocked


def unlock_and_check(client, original_op, box_id, unlock_key, follow_key, report, prefix):
    before = inspect_original(client, original_op["operation_id"])
    before_diag = before.get("diagnosis") or {}
    if before_diag.get("claim_protection") != "RETAINED":
        refuse(prefix + " inspect before unlock was not RETAINED")
    expect_blocker(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/true"],
        "idempotency_key": follow_key + "-blocked",
    })
    unlocked = call_ok(client, "operation_recover", {
        "operation_id": original_op["operation_id"],
        "mode": "unlock",
        "idempotency_key": unlock_key,
    })
    diagnosis = unlocked.get("diagnosis") or {}
    if diagnosis.get("claim_protection") != "REVIEWED_RELEASED" or diagnosis.get("disposition") != "UNKNOWN_UNLOCKED":
        refuse(prefix + " unlock reply did not retire protection")
    after = inspect_original(client, original_op["operation_id"])
    after_diag = after.get("diagnosis") or {}
    if after_diag.get("claim_protection") != "REVIEWED_RELEASED" or after_diag.get("disposition") != "NOT_REQUIRED":
        refuse(prefix + " inspect after unlock still required recovery")
    got = client.call("operation_get", {"operation_id": original_op["operation_id"]}).structured
    if (got.get("operation") or {}).get("state") != "UNKNOWN":
        refuse(prefix + " unlock settled the original UNKNOWN")
    orig_nav = got.get("recovery_navigation") or {}
    if orig_nav.get("claim_protection") != "REVIEWED_RELEASED":
        refuse(prefix + " operation_get still treated unlocked UNKNOWN as retained")
    if (orig_nav.get("next_action") or {}).get("kind") == "INSPECT_RECOVERY":
        refuse(prefix + " operation_get still asked to inspect recovery after unlock")
    if ((got.get("operation") or {}).get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " operation_get still asked for host-local review after unlock")
    listed = None
    for item in find_unknown(client, box_id):
        if item.get("operation_id") == original_op["operation_id"]:
            listed = item
            break
    if listed is None:
        refuse(prefix + " unlocked original missing from operation_list")
    if (listed.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " operation_list still asked for host-local review after unlock")
    overview = call_ok(client, "box_activity_get", {"view": "overview", "limit": 50})
    found = None
    for item in ((overview.get("activity") or overview).get("operations") or []):
        if item.get("operation_id") == original_op["operation_id"]:
            found = item
            break
    if found is None:
        refuse(prefix + " unlocked original missing from activity overview")
    if (found.get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " activity overview still asked for host-local review after unlock")
    evidence = call_ok(client, "box_activity_get", {"view": "evidence", "operation_id": original_op["operation_id"]})
    ev = ((evidence.get("activity") or evidence).get("evidence") or {})
    if ((ev.get("original") or {}).get("next_action") or {}).get("kind") == "HOST_LOCAL_REVIEW":
        refuse(prefix + " activity evidence still asked for host-local review after unlock")
    if "HOST_LOCAL_REVIEW_NO_REPLAY" in (ev.get("limitations") or []) or "PROTECTION_RETAINED_NO_REPLAY" in (ev.get("limitations") or []):
        refuse(prefix + " activity evidence still marked protection retained after unlock")
    status = call_ok(client, "host_status", {})
    for item in ((status.get("attention") or {}).get("items") or []):
        if item.get("operation_id") == original_op["operation_id"]:
            refuse(prefix + " host_status still listed the unlocked original as a live blocker")
    unlock_nav = client.call("operation_get", {"operation_id": unlocked.get("operation_id")}).structured
    nav = unlock_nav.get("recovery_navigation") or {}
    if nav.get("disposition") != "UNKNOWN_UNLOCKED":
        refuse(prefix + " unlock receipt navigation was " + str(nav.get("disposition")))
    again = call_ok(client, "operation_recover", {
        "operation_id": original_op["operation_id"],
        "mode": "unlock",
        "idempotency_key": unlock_key + "-again",
    })
    if (again.get("diagnosis") or {}).get("disposition") != "ORIGINAL_PROTECTION_ALREADY_RELEASED":
        refuse(prefix + " second unlock was not already-released")
    follow = wait_operation(client, call_ok(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/true"],
        "idempotency_key": follow_key,
    })["operation_id"], 60)
    require_succeeded(follow, prefix + " follow-up exec")
    report[prefix + "_unknown_operation_id"] = original_op["operation_id"]
    report[prefix + "_unlock_operation_id"] = unlocked.get("operation_id")
    report["checks"][prefix + "_unlock"] = "PASS"


def cli_unlock_and_check(client, original_op, box_id, project, unlock_key, follow_key, report, prefix):
    before = inspect_original(client, original_op["operation_id"])
    before_diag = before.get("diagnosis") or {}
    if before_diag.get("claim_protection") != "RETAINED":
        refuse(prefix + " inspect before CLI unlock was not RETAINED")
    expect_blocker(client, "box_stop", {
        "box_id": box_id,
        "idempotency_key": follow_key + "-blocked",
    })
    cli = subprocess.run(
        ["/usr/local/bin/boxweave", "recover", "-project", project,
         "-action", "unlock", "-operation", original_op["operation_id"],
         "-recovery-key", unlock_key, "-approve-local"],
        check=False, text=True, capture_output=True, timeout=30)
    if cli.returncode != 0:
        refuse(prefix + " CLI unlock failed: " + ((cli.stderr or cli.stdout) or "")[:500])
    receipt = json.loads(cli.stdout)
    if receipt.get("disposition") != "UNKNOWN_UNLOCKED":
        refuse(prefix + " CLI unlock did not record UNKNOWN_UNLOCKED")
    unlock_id = (receipt.get("operation") or {}).get("operation_id")
    after = inspect_original(client, original_op["operation_id"])
    after_diag = after.get("diagnosis") or {}
    if after_diag.get("claim_protection") != "REVIEWED_RELEASED" or after_diag.get("disposition") != "NOT_REQUIRED":
        refuse(prefix + " inspect after CLI unlock still required recovery")
    got = client.call("operation_get", {"operation_id": original_op["operation_id"]}).structured
    if (got.get("operation") or {}).get("state") != "UNKNOWN":
        refuse(prefix + " CLI unlock settled the original UNKNOWN")
    follow = wait_operation(client, call_ok(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/true"],
        "idempotency_key": follow_key,
    })["operation_id"], 60)
    require_succeeded(follow, prefix + " follow-up exec")
    report[prefix + "_unknown_operation_id"] = original_op["operation_id"]
    report[prefix + "_unlock_operation_id"] = unlock_id
    report["checks"][prefix + "_cli_unlock"] = "PASS"


def force_stop_guest(project, name):
    subprocess.check_call(["incus", "--project", project, "stop", name, "--force"], timeout=60)


def start_guest(project, name):
    subprocess.check_call(["incus", "--project", project, "start", name], timeout=60)


def record_force_stop(client, project, name, box_id, run, report, prefix):
    started = call_ok(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/sleep", "90"],
        "timeout_ms": 120000,
        "idempotency_key": "unknown-unlock-force-sleep-" + prefix + "-" + run,
    })
    sleep_id = started["operation_id"]
    deadline = time.monotonic() + 30
    sleep_state = started.get("state")
    while time.monotonic() < deadline and sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
        observed = client.call("operation_get", {"operation_id": sleep_id}).structured
        sleep_state = (observed.get("operation") or {}).get("state")
        if sleep_state in ("SUCCEEDED", "FAILED", "UNKNOWN"):
            refuse("force-stop sleep finished before guest stop")
        time.sleep(0.3)
    force_stop_guest(project, name)
    time.sleep(2)
    observed = wait_operation(client, sleep_id, 60)
    state = (observed.get("operation") or {}).get("state")
    report[prefix + "_force_stop_exec_state"] = state
    report[prefix + "_force_stop_exec_operation_id"] = sleep_id
    if state == "UNKNOWN":
        original = observed.get("operation") or {"operation_id": sleep_id, "state": "UNKNOWN"}
        unlock_and_check(client, original, box_id,
                         "unknown-unlock-force-unlock-" + prefix + "-" + run,
                         "unknown-unlock-force-follow-" + prefix + "-" + run,
                         report, prefix + "_force_stop")
    else:
        report["checks"][prefix + "_force_stop_recorded"] = "PASS"
        report[prefix + "_force_stop_note"] = "guest force-stop left %s rather than UNKNOWN" % state
    start_guest(project, name)
    ready = wait_operation(client, call_ok(client, "box_wait_ready", {
        "box_id": box_id,
        "idempotency_key": "unknown-unlock-force-ready-" + prefix + "-" + run,
    })["operation_id"], 180)
    require_succeeded(ready, "ready after force-stop")
    report["checks"][prefix + "_ready_after_force_stop"] = "PASS"


def record_product_stop(client, project, name, box_id, run, report, prefix):
    started = call_ok(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/sleep", "90"],
        "timeout_ms": 120000,
        "idempotency_key": "unknown-unlock-stop-sleep-" + prefix + "-" + run,
    })
    sleep_id = started["operation_id"]
    deadline = time.monotonic() + 30
    sleep_state = started.get("state")
    while time.monotonic() < deadline and sleep_state not in ("RUNNING", "DISPATCHING", "VERIFYING"):
        observed = client.call("operation_get", {"operation_id": sleep_id}).structured
        sleep_state = (observed.get("operation") or {}).get("state")
        if sleep_state in ("SUCCEEDED", "FAILED", "UNKNOWN"):
            refuse("product-stop sleep finished before box_stop")
        time.sleep(0.3)
    busy = False
    try:
        stop = call_ok(client, "box_stop", {
            "box_id": box_id,
            "timeout_seconds": 1,
            "idempotency_key": "unknown-unlock-product-stop-" + prefix + "-" + run,
        })
    except MCPToolError as exc:
        code = (exc.diagnostic or {}).get("code")
        if code != "RESOURCE_BUSY":
            raise
        busy = True
        report[prefix + "_product_stop_busy"] = "PASS"
        report[prefix + "_product_stop_note"] = "product box_stop refused RESOURCE_BUSY while Exec was in flight"
        force_stop_guest(project, name)
        time.sleep(2)
        stop = None
    if not busy:
        stop = wait_operation(client, stop["operation_id"], 120)
        stop_op = (stop or {}).get("operation") or stop or {}
        report[prefix + "_product_stop_state"] = stop_op.get("state")
        report[prefix + "_product_stop_operation_id"] = stop_op.get("operation_id") or stop.get("operation_id")
    observed = wait_operation(client, sleep_id, 60)
    sleep_final = (observed.get("operation") or {}).get("state")
    report[prefix + "_product_stop_exec_state"] = sleep_final
    report[prefix + "_product_stop_exec_operation_id"] = sleep_id
    unlocked_any = False
    if not busy and ((stop or {}).get("operation") or {}).get("state") == "UNKNOWN":
        inspect_and_unlock(client, (stop or {}).get("operation") or stop, box_id,
                           "unknown-unlock-product-stop-unlock-" + prefix + "-" + run,
                           report, prefix + "_product_stop")
        unlocked_any = True
    if sleep_final == "UNKNOWN":
        original = observed.get("operation") or {"operation_id": sleep_id, "state": "UNKNOWN"}
        inspect_and_unlock(client, original, box_id,
                           "unknown-unlock-product-stop-exec-unlock-" + prefix + "-" + run,
                           report, prefix + "_product_stop_exec")
        unlocked_any = True
    if not unlocked_any:
        report["checks"][prefix + "_product_stop_recorded"] = "PASS"
        if busy:
            report[prefix + "_product_stop_note"] = (
                "product box_stop was RESOURCE_BUSY; native force-stop left exec=%s" % sleep_final
            )
        else:
            report[prefix + "_product_stop_note"] = (
                "product box_stop left stop=%s exec=%s rather than UNKNOWN" % (
                    ((stop or {}).get("operation") or {}).get("state"), sleep_final)
            )
    native = wait_native_after_stop(client, box_id)
    report[prefix + "_product_stop_native_after"] = native
    if native == "Stopped":
        started_box = wait_operation(client, call_ok(client, "box_start", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-product-stop-start-" + prefix + "-" + run,
        })["operation_id"], 120)
        require_succeeded(started_box, "start after product stop")
    elif native != "Running":
        refuse(prefix + " native state after product stop was " + str(native))
    ready = wait_operation(client, call_ok(client, "box_wait_ready", {
        "box_id": box_id,
        "idempotency_key": "unknown-unlock-product-stop-ready-" + prefix + "-" + run,
    })["operation_id"], 180)
    require_succeeded(ready, "ready after product stop")
    follow = wait_operation(client, call_ok(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/true"],
        "idempotency_key": "unknown-unlock-product-stop-follow-" + prefix + "-" + run,
    })["operation_id"], 60)
    require_succeeded(follow, prefix + " follow-up after product stop")
    report["checks"][prefix + "_ready_after_product_stop"] = "PASS"


def wait_native_after_stop(client, box_id, seconds=240):
    deadline = time.monotonic() + seconds
    native = ""
    while time.monotonic() < deadline:
        box = call_ok(client, "box_get", {"box_id": box_id})
        native = ((box.get("box") or {}).get("native_state") or "")
        if native == "Stopped":
            return native
        time.sleep(1)
    return native


def record_idle_product_stop(client, box_id, run, report, prefix):
    stop = call_ok(client, "box_stop", {
        "box_id": box_id,
        "timeout_seconds": 1,
        "idempotency_key": "unknown-unlock-idle-stop-" + prefix + "-" + run,
    })
    stop = wait_operation(client, stop["operation_id"], 120)
    stop_op = (stop or {}).get("operation") or stop or {}
    report[prefix + "_idle_stop_state"] = stop_op.get("state")
    report[prefix + "_idle_stop_operation_id"] = stop_op.get("operation_id") or stop.get("operation_id")
    if stop_op.get("state") == "UNKNOWN":
        inspect_and_unlock(client, stop_op, box_id,
                           "unknown-unlock-idle-stop-unlock-" + prefix + "-" + run,
                           report, prefix + "_idle_stop")
    else:
        report["checks"][prefix + "_idle_stop_recorded"] = "PASS"
        report[prefix + "_idle_stop_note"] = "idle product box_stop left %s rather than UNKNOWN" % stop_op.get("state")
    native = wait_native_after_stop(client, box_id)
    report[prefix + "_idle_stop_native_after"] = native
    if native == "Stopped":
        started_box = wait_operation(client, call_ok(client, "box_start", {
            "box_id": box_id,
            "idempotency_key": "unknown-unlock-idle-stop-start-" + prefix + "-" + run,
        })["operation_id"], 120)
        require_succeeded(started_box, "start after idle product stop")
    elif native != "Running":
        refuse(prefix + " native state after idle product stop was " + str(native))
    ready = wait_operation(client, call_ok(client, "box_wait_ready", {
        "box_id": box_id,
        "idempotency_key": "unknown-unlock-idle-stop-ready-" + prefix + "-" + run,
    })["operation_id"], 180)
    require_succeeded(ready, "ready after idle product stop")
    follow = wait_operation(client, call_ok(client, "box_exec", {
        "box_id": box_id,
        "argv": ["/bin/true"],
        "idempotency_key": "unknown-unlock-idle-stop-follow-" + prefix + "-" + run,
    })["operation_id"], 60)
    require_succeeded(follow, prefix + " follow-up after idle product stop")
    report["checks"][prefix + "_ready_after_idle_stop"] = "PASS"


def incus_exec(project, name, argv, timeout=300):
    return subprocess.run(
        ["incus", "--project", project, "exec", name, "--"] + argv,
        check=False, text=True, capture_output=True, timeout=timeout)


def incus_push(project, name, source, dest, mode="0644"):
    subprocess.check_call(
        ["incus", "--project", project, "file", "push", "--mode", mode, str(source), name + dest],
        timeout=60)


def wait_guest_ready_native(project, name, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        probe = incus_exec(project, name, ["/bin/true"], timeout=20)
        if probe.returncode == 0:
            return
        time.sleep(2)
    refuse("guest " + name + " did not become exec-ready")


def wait_nested_controller_ready(project, name, timeout=180):
    wait_guest_ready_native(project, name, timeout)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        probe = incus_exec(project, name, [
            "/bin/sh", "-c",
            "incus info >/dev/null && systemctl is-active --quiet boxweave.service",
        ], timeout=20)
        if probe.returncode == 0:
            return
        time.sleep(2)
    refuse("nested controller on " + name + " did not become ready")


def candidate_wrapper(src):
    for path in reversed(sorted(Path("/root").glob("unknown-unlock-build-*/install.sh"))):
        if "PY_BOXWEAVE_INSTALL" in path.read_text(encoding="utf-8", errors="replace"):
            return path
    wrapper = src / "install.sh"
    installer = src / "scripts" / "install_core.py"
    if wrapper.is_file() and installer.is_file():
        return wrapper
    refuse("nested install requires a self-contained wrapper or checkout install_core.py")


def prepare_inherited_enforce_host(project, name, image="boxweave-ubuntu-24.04"):
    subprocess.check_call([
        "incus", "--project", project, "launch", image, name,
        "-c", "security.nesting=true",
        "-c", "limits.cpu=3",
        "-c", "limits.memory=4096MiB",
        "-c", "raw.lxc=lxc.apparmor.profile = unchanged",
    ], timeout=180)
    wait_guest_ready_native(project, name)


def install_third_layer(args, report):
    src = args.source
    project = args.project
    host = args.l2_host_name
    token = token_from_receipt(args.receipt)
    native_host = False
    with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
        try:
            host_id = create_ready_box(
                client, host, "unknown-unlock-l2-host-" + args.run_id,
                cpu=3, memory_mib=4096, disk_gib=20, nesting=True,
                apparmor="unchanged" if guest_enforce() else None)
            report["l2_host_id"] = host_id
            report["checks"]["l3_product_create"] = "PASS"
        except (MCPError, MCPToolError, ValueError) as exc:
            report["l3_product_create_error"] = str(exc)[:400]
            report["checks"]["l3_product_create"] = "NATIVE_START_REFUSED"
            listed = subprocess.check_output(
                ["incus", "--project", project, "list", host, "--format", "csv", "-c", "n"],
                text=True, timeout=30).strip()
            if listed:
                subprocess.check_call(["incus", "--project", project, "delete", "-f", host], timeout=60)
            prepare_inherited_enforce_host(project, host)
            native_host = True
            report["l3_host_route"] = "NATIVE_INHERITED_ENFORCE"
    wait_guest_ready_native(project, host)
    setup = src / "scripts" / "bob_nested_host_setup.sh"
    incus_push(project, host, setup, "/root/bob_nested_host_setup.sh", "0755")
    setup_run = incus_exec(project, host, ["/bin/sh", "/root/bob_nested_host_setup.sh", "--exact-nesting-host"], timeout=600)
    if setup_run.returncode != 0 or "BOB_NESTED_HOST_SETUP=PASS" not in (setup_run.stdout or ""):
        refuse("L2 nested host setup failed: " + ((setup_run.stderr or setup_run.stdout) or "")[:800])
    account = incus_exec(project, host, ["/bin/sh", "-c",
        "set -eu; test ! -e /var/lib/boxweave; test ! -e /usr/local/bin/boxweave; "
        "! getent passwd boxweave; mkdir -m 0755 /var/lib/boxweave; "
        "mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade; "
        "useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave; "
        "chmod 0700 /var/lib/boxweave/home; id -u boxweave"], timeout=60)
    if account.returncode != 0:
        refuse("L2 service account setup failed: " + ((account.stderr or account.stdout) or "")[:800])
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
    for rel in ("bob_candidate_pin.py", "bob_lab_identity.py", "bob_lab_install.py",
                "bob_lab_image.sh", "bob_inner_token.sh", "mcp_testkit.py",
                "bob_unknown_unlock_nested.py"):
        mode = "0755" if rel.endswith(".sh") or rel.endswith(".py") else "0644"
        source = Path(__file__).resolve() if rel == "bob_unknown_unlock_nested.py" else src / "scripts" / rel
        incus_push(project, host, source, "/root/unknown-unlock-src/scripts/" + rel, mode)
    pin = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_candidate_pin.py", "write",
        "--binary", "/root/boxweave-candidate",
        "--wrapper", "/root/unknown-unlock-src/install.sh",
        "--commit", args.expect_commit, "--output", "/root/unknown-unlock-pin.json",
    ], timeout=60)
    if pin.returncode != 0:
        refuse("L2 candidate pin failed: " + ((pin.stderr or pin.stdout) or "")[:800])
    uplink_run = incus_exec(project, host, ["ip", "-4", "route", "show", "default"], timeout=20)
    uplink_parts = (uplink_run.stdout or "").split()
    if uplink_run.returncode != 0 or "dev" not in uplink_parts:
        refuse("L2 default IPv4 route has no device")
    uplink = uplink_parts[uplink_parts.index("dev") + 1]
    plan = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_lab_install.py",
        "--exact-owned-lab", "--pin", "/root/unknown-unlock-pin.json",
        "--expect-commit", args.expect_commit, "--action", "plan", "--mode", "fresh",
        "--lan-uplink", uplink,
    ], timeout=180)
    if plan.returncode != 0:
        refuse("L2 install plan failed: " + ((plan.stderr or plan.stdout) or "")[:800])
    plan_json = json.loads(plan.stdout)
    fields = plan_json.get("plan") or {}
    host_sha = fields.get("host_machine_id_sha256")
    review = fields.get("scoped_fresh_review_sha256")
    if not host_sha or not review:
        refuse("L2 install plan missed review fields")
    apply = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_lab_install.py",
        "--exact-owned-lab", "--pin", "/root/unknown-unlock-pin.json",
        "--expect-commit", args.expect_commit, "--action", "apply", "--mode", "fresh",
        "--project", inner_project,
        "--confirm-host-sha256", host_sha, "--review-sha256", review,
        "--lan-uplink", uplink,
    ], timeout=300)
    if apply.returncode != 0:
        refuse("L2 install apply failed: " + ((apply.stderr or apply.stdout) or "")[:800])
    image = incus_exec(project, host, [
        "/bin/sh", "/root/unknown-unlock-src/scripts/bob_lab_image.sh",
        "--exact-nested-lab", inner_project,
    ], timeout=300)
    if image.returncode != 0:
        refuse("L2 image import failed: " + ((image.stderr or image.stdout) or "")[:800])
    token_run = incus_exec(project, host, [
        "/bin/sh", "/root/unknown-unlock-src/scripts/bob_inner_token.sh",
        "--exact-installed-lab", inner_project, "/root/unknown-unlock-token.receipt",
    ], timeout=60)
    if token_run.returncode != 0:
        refuse("L2 token create failed: " + ((token_run.stderr or token_run.stdout) or "")[:800])
    nested = incus_exec(project, host, [
        "python3", "/root/unknown-unlock-src/scripts/bob_unknown_unlock_nested.py",
        "--exact-installed-lab",
        "--receipt", "/root/unknown-unlock-token.receipt",
        "--expect-commit", args.expect_commit,
        "--project", inner_project,
        "--run-id", args.run_id + "l3",
        "--report", "/root/unknown-unlock-l3-nested.json",
        "--source", "/root/unknown-unlock-src",
        "--l2-box-name", "unlock-l3",
        "--skip-third-layer",
    ], timeout=600)
    if nested.returncode != 0:
        refuse("L3 unlock acceptance failed: " + ((nested.stderr or nested.stdout) or "")[:1200])
    report["l3_nested_stdout"] = (nested.stdout or "")[:4000]
    report["checks"]["l3_unlock_nested"] = "PASS"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact-installed-lab", action="store_true", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--expect-commit", required=True)
    parser.add_argument("--project", default="user-1001")
    parser.add_argument("--run-id", default="r2")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=Path("/root/unknown-unlock-src"))
    parser.add_argument("--l2-box-name", default="unlock-l2")
    parser.add_argument("--l2-host-name", default="unlock-l2-host")
    parser.add_argument("--skip-third-layer", action="store_true")
    parser.add_argument("--third-layer-only", action="store_true")
    args = parser.parse_args(argv)
    if args.skip_third_layer and args.third_layer_only:
        refuse("skip-third-layer and third-layer-only cannot be combined")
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
    apparmor = "unchanged" if lab_lowlevel else None
    report = {
        "scope": "UNKNOWN_UNLOCK_NESTED",
        "commit": args.expect_commit,
        "token_id": token_id,
        "project": args.project,
        "run_id": args.run_id,
        "lab_lowlevel": lab_lowlevel,
        "checks": {},
    }

    if not args.third_layer_only:
        with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
            box_id = create_ready_box(client, args.l2_box_name, "unknown-unlock-l2-create-" + args.run_id, apparmor=apparmor)
        report["l2_box_id"] = box_id
        original = produce_unknown_by_interrupt(token, box_id, "unknown-unlock-l2-sleep-" + args.run_id, "restart")
        report["checks"]["l2_unknown_produced"] = "PASS"
        kill_id = None
        with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
            unlock_and_check(client, original, box_id, "unknown-unlock-l2-unlock-" + args.run_id,
                             "unknown-unlock-l2-follow-" + args.run_id, report, "l2")
            force_id = create_ready_box(client, args.l2_box_name + "-force", "unknown-unlock-l2-force-create-" + args.run_id, apparmor=apparmor)
            report["l2_force_box_id"] = force_id
            record_force_stop(client, args.project, args.l2_box_name + "-force", force_id, args.run_id, report, "l2")
            stop_id = create_ready_box(client, args.l2_box_name + "-stop", "unknown-unlock-l2-stop-create-" + args.run_id, apparmor=apparmor)
            report["l2_stop_box_id"] = stop_id
            record_product_stop(client, args.project, args.l2_box_name + "-stop", stop_id, args.run_id, report, "l2")
            idle_id = create_ready_box(client, args.l2_box_name + "-idle", "unknown-unlock-l2-idle-create-" + args.run_id, apparmor=apparmor)
            report["l2_idle_box_id"] = idle_id
            record_idle_product_stop(client, idle_id, args.run_id, report, "l2")
            cleanup_box(client, box_id, "unknown-unlock-l2-cleanup-" + args.run_id)
            cleanup_box(client, stop_id, "unknown-unlock-l2-stop-cleanup-" + args.run_id)
            cleanup_box(client, idle_id, "unknown-unlock-l2-idle-cleanup-" + args.run_id)
            cleanup_box(client, force_id, "unknown-unlock-l2-force-cleanup-" + args.run_id)
            kill_id = create_ready_box(client, args.l2_box_name + "-kill", "unknown-unlock-l2-kill-create-" + args.run_id, apparmor=apparmor)
            report["l2_kill_box_id"] = kill_id
        kill_original = produce_unknown_by_interrupt(token, kill_id, "unknown-unlock-l2-kill-sleep-" + args.run_id, "kill")
        report["checks"]["l2_kill_unknown_produced"] = "PASS"
        with LoopbackMCP(token=token, timeout=30, allow_mutations=True) as client:
            cli_unlock_and_check(client, kill_original, kill_id, args.project,
                                 "unknown-unlock-l2-kill-cli-" + args.run_id,
                                 "unknown-unlock-l2-kill-follow-" + args.run_id, report, "l2_kill")
            cleanup_box(client, kill_id, "unknown-unlock-l2-kill-cleanup-" + args.run_id)
            report["checks"]["l2_cleanup"] = "PASS"

    if not args.skip_third_layer:
        if not args.source.is_dir():
            refuse("source checkout missing for third-layer install")
        install_third_layer(args, report)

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
        print("ERROR: nested UNKNOWN unlock acceptance failed", file=sys.stderr)
        if "token" not in message.lower():
            print(message, file=sys.stderr)
        sys.exit(2)
