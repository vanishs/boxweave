#!/usr/bin/env python3
"""Faster populated two-ACL interrupt.

Polls ACL ETags only, so conversion can be observed before the apply
completes. Interrupts after at least two ETags change while one remains.
Does not resume.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time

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


def boxes() -> list[dict]:
    rows = json.loads(run(["incus", "list", "--project", PROJECT, "--format", "json"]).stdout)
    out = []
    for row in rows:
        eth0 = (row.get("expanded_devices") or {}).get("eth0") or {}
        cfg = row.get("expanded_config") or {}
        out.append(
            {
                "name": row["name"],
                "status": row.get("status"),
                "autostart": cfg.get("boot.autostart"),
                "acl": eth0.get("security.acls"),
                "uuid": (row.get("config") or {}).get("volatile.uuid"),
            }
        )
    return out


def etags() -> dict[str, str]:
    raw = run(["incus", "network", "acl", "list", "--project", "default", "--format", "json"]).stdout
    found = {}
    for row in json.loads(raw):
        name = row.get("name")
        if name and name.startswith("bw-peer-") and name != "bw-peer-quarantine":
            found[name] = json.dumps(
                {"ingress": row.get("ingress"), "egress": row.get("egress"), "config": row.get("config")},
                sort_keys=True,
            )
    return found


def snapshot() -> dict:
    rows = boxes()
    tags = etags()
    mapped = {}
    for row in rows:
        acl = row.get("acl")
        if not acl:
            raise SystemExit(f"missing ACL on {row['name']}")
        mapped[row["name"]] = {"acl": acl, "etag": tags.get(acl, ""), "uuid": row.get("uuid")}
        if not mapped[row["name"]]["etag"]:
            raise SystemExit(f"ACL body snapshot incomplete for {row['name']}")
    return {"boxes": rows, "acls": mapped}


def converted(before: dict, now: dict) -> tuple[list[str], list[str]]:
    changed, same = [], []
    for name, pre in before["acls"].items():
        cur = now["acls"][name]
        if cur["etag"] != pre["etag"]:
            changed.append(name)
        else:
            same.append(name)
    return changed, same


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 4 or sys.argv[1] != "--exact-populated-v171-lab":
        raise SystemExit("usage: pr333_a9_interrupt_two_acl_r2.py --exact-populated-v171-lab WRAPPER PLAN_ARGS...")
    wrapper = sys.argv[2]
    plan_args = sys.argv[3:]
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
    if any(not row["etag"] for row in before["acls"].values()):
        raise SystemExit("ACL etag snapshot incomplete")
    plan = run([wrapper, "--plan", *plan_args]).stdout
    print(plan, flush=True)
    host = field(plan, "host_machine_id_sha256")
    review = field(plan, "upgrade_review_sha256")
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
    for _ in range(2000):
        now = snapshot()
        changed, same = converted(before, now)
        if len(changed) >= 2 and same:
            observed = status(wrapper)
            print("INTERRUPT_STATUS", flush=True)
            print(observed, flush=True)
            print("ACL_CHANGED", json.dumps(sorted(changed)), flush=True)
            print("ACL_UNCHANGED", json.dumps(sorted(same)), flush=True)
            os.killpg(apply.pid, signal.SIGTERM)
            time.sleep(0.2)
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
        time.sleep(0.02)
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
