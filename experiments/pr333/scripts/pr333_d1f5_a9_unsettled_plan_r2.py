#!/usr/bin/env python3
"""Refuse a v1.7.1 to d1f5 LAN hop while an inner create original is in flight.

Stops leftover running Boxes first so a running-Box refusal cannot hide the
unsettled-originals check. Starts box_create without waiting, plans immediately,
then settles the create original. Does not apply. Does not print tokens.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

CAND = Path("/root/pr333/candidate")
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
RECEIPT = Path("/root/pr333/a9g.receipt")
IMAGE = "boxweave-ubuntu-24.04"
LEFTOVER = "pr333-d1f5-a9g-unsettled"
BOX = "pr333-d1f5-a9g-unsettled-r2"
STAMP = "20261222a9gr2"


def run(argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, check=check, text=True, capture_output=True)


def listed(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9g", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def settle_sleep_and_stop(client: LoopbackMCP, box: dict) -> None:
    box_id = box["box_id"]
    page = client.call("operation_list", {"box_id": box_id, "limit": 20}).structured
    for op in (page.get("page") or page).get("operations") or page.get("operations") or []:
        if op.get("action") == "box_exec" and op.get("state") not in (
            "SUCCEEDED",
            "FAILED",
            "CANCELLED",
            "UNKNOWN",
            "TIMED_OUT",
        ):
            done = client.poll_operation(op["operation_id"], seconds=150)
            print("LEFTOVER_EXEC", op["operation_id"], done["state"], flush=True)
    native = box.get("native_state") or box.get("state")
    print("LEFTOVER_STATE", box.get("name"), box_id, native, flush=True)
    if native == "Running":
        succeed(client, "box_stop", {"box_id": box_id}, f"pr333-a9g-stop-leftover-{STAMP}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-v171-lab"]:
        raise SystemExit("usage: pr333_d1f5_a9_unsettled_plan_r2.py --exact-empty-v171-lab")
    info = run(["/usr/local/bin/boxweave", "build-info"]).stdout
    print("INSTALLED", info.strip(), flush=True)
    if '"version":"1.7.1"' not in info:
        raise SystemExit("lab is not v1.7.1")
    digest = hashlib.sha256((CAND / "boxweave").read_bytes()).hexdigest()
    if digest != EXPECT:
        raise SystemExit(f"candidate digest {digest} != {EXPECT}")
    if not RECEIPT.exists():
        raise SystemExit("inner receipt missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        if LEFTOVER in boxes:
            settle_sleep_and_stop(client, boxes[LEFTOVER])
            boxes = listed(client)
        if BOX in boxes:
            raise SystemExit("r2 box already exists; refuse to reuse an unsettled fixture")
        reply = client.call(
            "box_create",
            {
                "name": BOX,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": True,
                "start": False,
                "idempotency_key": f"pr333-a9g-create-{STAMP}",
                "work_ref": "pr333-a9g",
                "agent_ref": "pr333-owner",
            },
        ).structured
        op_id = reply["operation_id"]
        print("UNSETTLED_OP", op_id, reply.get("state"), flush=True)
        time.sleep(0.2)
        current = client.call("operation_get", {"operation_id": op_id}).structured
        state = (current.get("operation") or current).get("state")
        print("UNSETTLED_STATE", state, flush=True)
        if state in ("SUCCEEDED", "FAILED", "CANCELLED", "UNKNOWN", "TIMED_OUT"):
            raise SystemExit(f"create original settled before plan: {state}")
        plan = run(
            [
                str(CAND / "install.sh"),
                "--upgrade",
                "--plan",
                "--lan-uplink",
                "@default",
                "--lan-protected",
                PROTECTED,
                "--local-binary",
                str(CAND / "boxweave"),
                "--sha256",
                EXPECT,
            ],
            check=False,
        )
        print("PLAN_RC", plan.returncode, flush=True)
        print(plan.stdout, plan.stderr, flush=True)
        text = (plan.stdout or "") + (plan.stderr or "")
        pending = None
        ready = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("{") and "pending_originals" in stripped:
                try:
                    data = json.loads(stripped)
                except ValueError:
                    continue
                pending = data.get("pending_originals")
                ready = data.get("ready")
        print("PENDING", pending, "READY", ready, flush=True)
        done = client.poll_operation(op_id, seconds=240)
        print("SETTLED_OP", op_id, done["state"], flush=True)
        if plan.returncode == 0 and ready is True:
            raise SystemExit("plan remained ready while an inner original was unsettled")
        if (
            "LAN_MIGRATION_REQUIRES_SETTLED_ORIGINALS" not in text
            and "UPGRADE_UNSETTLED_ORIGINALS" not in text
        ):
            raise SystemExit("plan did not report an unsettled-originals blocker")
        boxes = listed(client)
        if BOX in boxes and (boxes[BOX].get("native_state") == "Running"):
            succeed(client, "box_stop", {"box_id": boxes[BOX]["box_id"]}, f"pr333-a9g-stop-{STAMP}")
    print("PR333_A9_UNSETTLED_PLAN=PASS op=" + op_id, flush=True)


if __name__ == "__main__":
    main()
