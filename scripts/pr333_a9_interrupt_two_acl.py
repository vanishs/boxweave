#!/usr/bin/env python3
"""Interrupt a populated v1.7.1 upgrade after two ACLs have converted.

Starts the reviewed apply, waits until at least two Box ACLs differ from
their preimage while at least one other Box ACL is still unchanged, then
kills that process group. Does not resume. Resume is a separate original.
Requires every owned Box stopped with autostart false.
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


def run(argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, check=check, text=True, capture_output=True)


def field(text: str, name: str) -> str:
    prefix = name + "="
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.split("=", 1)[1].strip()
    raise SystemExit(f"missing {name}")


def status(wrapper: str) -> str:
    proc = run([wrapper, "--upgrade-status"], check=False)
    return (proc.stdout or "") + (proc.stderr or "")


def instances() -> list[dict]:
    raw = run(["incus", "list", "--project", PROJECT, "--format", "json"]).stdout
    rows = json.loads(raw)
    out = []
    for row in rows:
        name = row["name"]
        expanded = row.get("expanded_devices") or row.get("devices") or {}
        eth0 = expanded.get("eth0") or {}
        cfg = row.get("expanded_config") or row.get("config") or {}
        out.append(
            {
                "name": name,
                "status": row.get("status"),
                "autostart": cfg.get("boot.autostart"),
                "acl": eth0.get("security.acls"),
                "uuid": (row.get("config") or {}).get("volatile.uuid") or cfg.get("volatile.uuid"),
            }
        )
    return out


def acl_body(name: str) -> str:
    proc = run(["incus", "network", "acl", "show", name, "--project", "default"])
    return proc.stdout


def snapshot() -> dict:
    rows = instances()
    acls = {}
    for row in rows:
        acl = row.get("acl")
        if not acl:
            raise SystemExit(f"missing ACL on {row['name']}")
        acls[row["name"]] = {"acl": acl, "body": acl_body(acl), "uuid": row.get("uuid")}
    return {"boxes": rows, "acls": acls}


def converted(before: dict, now: dict) -> tuple[list[str], list[str]]:
    changed = []
    same = []
    for name, pre in before["acls"].items():
        cur = now["acls"].get(name)
        if cur is None:
            raise SystemExit(f"ACL disappeared for {name}")
        if cur["body"] != pre["body"]:
            changed.append(name)
        else:
            same.append(name)
    return changed, same


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 4 or sys.argv[1] != "--exact-populated-v171-lab":
        raise SystemExit("usage: pr333_a9_interrupt_two_acl.py --exact-populated-v171-lab WRAPPER PLAN_ARGS...")
    wrapper = sys.argv[2]
    plan_args = sys.argv[3:]
    if not os.access(wrapper, os.X_OK):
        raise SystemExit("wrapper is not executable")
    print("INVENTORY_BEFORE", flush=True)
    print(run(["/usr/local/bin/boxweave", "build-info"]).stdout, flush=True)
    before = snapshot()
    print("ACL_BEFORE", json.dumps({k: v["acl"] for k, v in before["acls"].items()}, sort_keys=True), flush=True)
    print("UUIDS_BEFORE", json.dumps({row["name"]: row["uuid"] for row in before["boxes"]}, sort_keys=True), flush=True)
    for row in before["boxes"]:
        if str(row.get("status", "")).upper() != "STOPPED" or str(row.get("autostart")) != "false":
            raise SystemExit(f"{row['name']} not stopped with autostart false")
    if len(before["acls"]) < 3:
        raise SystemExit("two-ACL interrupt needs at least three Box ACLs")
    plan = run([wrapper, "--plan", *plan_args]).stdout
    print(plan, flush=True)
    host = field(plan, "host_machine_id_sha256")
    review = field(plan, "upgrade_review_sha256")
    if len(host) != 64 or len(review) != 64:
        raise SystemExit("plan digests missing")
    print("REVIEW", review, flush=True)
    apply = subprocess.Popen(
        [
            wrapper,
            "--apply",
            "--project",
            PROJECT,
            "--confirm-host-sha256",
            host,
            "--upgrade-review-sha256",
            review,
            *plan_args,
        ],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    interrupted = False
    observed = ""
    last = before
    for _ in range(400):
        observed = status(wrapper)
        last = snapshot()
        changed, same = converted(before, last)
        if len(changed) >= 2 and same:
            print("INTERRUPT_STATUS", flush=True)
            print(observed, flush=True)
            print("ACL_CHANGED", json.dumps(sorted(changed)), flush=True)
            print("ACL_UNCHANGED", json.dumps(sorted(same)), flush=True)
            os.killpg(apply.pid, signal.SIGTERM)
            time.sleep(0.3)
            try:
                os.killpg(apply.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            apply.wait(timeout=10)
            interrupted = True
            break
        if apply.poll() is not None:
            out, err = apply.communicate()
            raise SystemExit(f"apply exited before two-ACL window\n{out}\n{err}\n{status(wrapper)}")
        time.sleep(0.05)
    if not interrupted:
        apply.wait()
        raise SystemExit("interrupt window missed")
    after = status(wrapper)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after, flush=True)
    post = snapshot()
    changed, same = converted(before, post)
    print("ACL_CHANGED_AFTER", json.dumps(sorted(changed)), flush=True)
    print("ACL_UNCHANGED_AFTER", json.dumps(sorted(same)), flush=True)
    print("UUIDS_AFTER", json.dumps({row["name"]: row["uuid"] for row in post["boxes"]}, sort_keys=True), flush=True)
    if '"phase": "IDLE"' in after or '"phase":"IDLE"' in after:
        raise SystemExit("original transaction completed; interrupt did not hold")
    if len(changed) < 2 or not same:
        raise SystemExit("interrupt did not leave a partial two-ACL conversion")
    print("HELD_REVIEW", review, flush=True)
    print("PR333_A9_INTERRUPT_TWO_ACL=HELD", flush=True)


if __name__ == "__main__":
    main()
