#!/usr/bin/env python3
"""Seed a settled populated LAN lab, then apply matching scoped full uninstall.

Creates two stopped Boxes through loopback MCP, then reviews and applies
uninstall. Does not unlock UNKNOWN originals or replay a refused uninstall.
Requires the installed d1f5cb76 controller.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a8.receipt")
PROJECT = "user-1001"
STAMP = "20261222d1f5a8p"
UNINSTALL = "/root/pr333/src/uninstall.sh"
BOXES = ("pr333-a8p-a", "pr333-a8p-b")
COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a8p")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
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


def ensure_stopped(client: LoopbackMCP, name: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        box_id = existing["box_id"]
        print(f"A8P_REUSE {name} {box_id} {existing.get('native_state')}", flush=True)
    else:
        created = succeed(
            client,
            "box_create",
            {
                "name": name,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": "local:boxweave-ubuntu-24.04",
                "internet": False,
                "start": True,
            },
            f"pr333-a8p-create-{name}-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id")
        if not box_id:
            raise SystemExit(f"create {name} missing box id")
        print(f"A8P_CREATED {name} {box_id}", flush=True)
        succeed(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec"]},
            f"pr333-a8p-ready-{name}-{STAMP}",
        )
    got = client.call("box_get", {"box_id": box_id}).structured
    box = got.get("box") or got
    autostart = (box.get("native_options") or {}).get("boot.autostart")
    if autostart != "false":
        succeed(
            client,
            "box_update",
            {"box_id": box_id, "boot.autostart": False},
            f"pr333-a8p-autostart-off-{name}-{STAMP}",
        )
    state = (client.call("box_get", {"box_id": box_id}).structured.get("box") or {}).get("native_state")
    if state != "Stopped":
        succeed(
            client,
            "box_stop",
            {"box_id": box_id, "timeout_seconds": 30},
            f"pr333-a8p-stop-{name}-{STAMP}",
        )
    after = client.call("box_get", {"box_id": box_id}).structured
    box = after.get("box") or after
    if box.get("native_state") != "Stopped" or (box.get("native_options") or {}).get("boot.autostart") != "false":
        raise SystemExit(f"{name} not settled: {box.get('native_state')} autostart={(box.get('native_options') or {}).get('boot.autostart')}")
    print(f"A8P_SETTLED {name} {box_id}", flush=True)
    return box_id


def run(argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, check=check, text=True, capture_output=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-populated-lan-lab"]:
        raise SystemExit("usage: pr333_d1f5_a8_populated_teardown.py --exact-populated-lan-lab")
    if not Path("/usr/local/bin/boxweave").exists():
        raise SystemExit("controller not installed")
    if not Path(UNINSTALL).is_file() or not Path("/root/pr333/src/scripts/uninstall_core.py").is_file():
        raise SystemExit("matching uninstaller source missing")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A8P_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("commit") != COMMIT:
        raise SystemExit("populated teardown requires d1f5cb76")
    token = token_from_receipt(RECEIPT)
    identities = {}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        for name in BOXES:
            identities[name] = ensure_stopped(client, name)
    print("A8P_IDENTITIES", json.dumps(identities, sort_keys=True), flush=True)
    print("INVENTORY_BEFORE", flush=True)
    print(run(["incus", "list", "--project", PROJECT, "--format", "csv", "-c", "n,s,config:volatile.uuid"]).stdout, flush=True)
    plan_out = run(["sh", UNINSTALL, "--scoped", "--plan", "--project", PROJECT, "--details"])
    plan = json.loads(plan_out.stdout)
    print("A8P_PLAN_READY", plan.get("ready"), "blockers", plan.get("blockers"), flush=True)
    if plan.get("ready") is not True:
        raise SystemExit(f"uninstall plan not ready: {plan.get('blockers')}")
    for key in ("host_machine_id_sha256", "review_sha256", "snapshot_sha256"):
        if len(plan.get(key) or "") != 64:
            raise SystemExit(f"missing {key}")
    apply = run(
        [
            "sh",
            UNINSTALL,
            "--scoped",
            "--full",
            "--project",
            PROJECT,
            "--approve-local",
            "--confirm-host-sha256",
            plan["host_machine_id_sha256"],
            "--confirm-review-sha256",
            plan["review_sha256"],
            "--expect-snapshot-sha256",
            plan["snapshot_sha256"],
        ],
        check=False,
    )
    print("UNINSTALL_RC", apply.returncode, flush=True)
    print(apply.stdout, apply.stderr, flush=True)
    if apply.returncode != 0:
        raise SystemExit(f"uninstall failed: {apply.returncode}")
    if Path("/usr/local/bin/boxweave").exists():
        raise SystemExit("controller binary remained after uninstall")
    if Path("/var/lib/boxweave/scoped/lan-boundary.json").exists():
        raise SystemExit("LAN record remained after uninstall")
    remaining = run(["incus", "list", "--project", PROJECT, "--format", "csv", "-c", "n"], check=False).stdout.strip()
    if remaining:
        raise SystemExit(f"owned Boxes remained after uninstall: {remaining}")
    tables = run(["nft", "list", "tables"], check=False).stdout
    if "bw_lan_" in tables:
        raise SystemExit("LAN table remained after uninstall")
    print("PR333_A8_POPULATED_TEARDOWN=PASS", flush=True)


if __name__ == "__main__":
    main()
