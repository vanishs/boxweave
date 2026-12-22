#!/usr/bin/env python3
"""PR #333 A6 route and incarnation drift on the d1f5cb76 installed lab.

Stops a disposable probe, attempts NIC route and volatile.uuid changes, and
requires Start to refuse if the native mutation succeeded. Project prevention
is recorded separately and is not treated as between-read injection proof.
Pins the d1f5cb76 candidate. Does not change project policy or print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
PROBE = "pr333-d1f5-a6-route"
PROJECT = "user-1001"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5a6r"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A6_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def incus(*args: str) -> str:
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True)


def listed_boxes(client: LoopbackMCP) -> dict:
    boxes = {}
    cursor = None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for row in page.get("boxes") or page.get("items") or []:
            boxes[row.get("name")] = row
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a6", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def snapshot(label: str) -> None:
    print(f"A6_SNAPSHOT {label}", flush=True)
    local = subprocess.run(
        ["incus", "--project", PROJECT, "config", "device", "show", PROBE],
        check=False,
        text=True,
        capture_output=True,
    )
    sys.stdout.write(local.stdout or local.stderr)
    uuid = incus("config", "get", PROBE, "volatile.uuid").strip()
    print("A6_UUID", uuid, flush=True)
    expanded = subprocess.check_output(
        ["incus", "--project", PROJECT, "config", "show", PROBE, "--expanded"],
        text=True,
    )
    for line in expanded.splitlines():
        if any(token in line.lower() for token in ("hwaddr", "vlan", "ipv4.address", "ipv4.routes", "eth0")):
            print("EXPANDED", line, flush=True)


def refuse_start(client: LoopbackMCP, box_id: str, key: str, label: str) -> None:
    try:
        reply = client.call(
            "box_start",
            {"box_id": box_id, "idempotency_key": key, "work_ref": "pr333-a6", "agent_ref": "pr333-owner"},
        ).structured
        done = client.poll_operation(reply["operation_id"], seconds=120)
        print(label, done["operation_id"], done["state"], done.get("error_class"), flush=True)
        if done["state"] == "SUCCEEDED":
            raise SystemExit(f"{label} succeeded after drift")
    except MCPToolError as exc:
        print(f"{label}_REFUSED", type(exc).__name__, str(exc)[:300], flush=True)


def native_set(args: list[str], label: str) -> bool:
    result = subprocess.run(
        ["incus", "--project", PROJECT, *args],
        check=False,
        text=True,
        capture_output=True,
    )
    print(label, result.returncode, (result.stderr or result.stdout).strip(), flush=True)
    return result.returncode == 0


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a6_route_incarnation.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if PROBE in boxes:
            raise SystemExit("probe already exists; refuse recreate")
        created = op(
            client,
            "box_create",
            {
                "name": PROBE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": False,
                "start": True,
            },
            f"pr333-a6r-create-{STAMP}",
        )
        boxes = listed_boxes(client)
        box_id = boxes[PROBE]["box_id"]
        print("PROBE_ID", box_id, flush=True)
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6r-ready-{STAMP}",
        )
        snapshot("before")
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6r-stop-{STAMP}")
        original_uuid = incus("config", "get", PROBE, "volatile.uuid").strip()
        print("A6_ORIGINAL_UUID", original_uuid, flush=True)
        route_ok = native_set(
            ["config", "device", "set", PROBE, "eth0", "ipv4.routes=10.0.0.0/8"],
            "A6_ROUTE_SET",
        )
        snapshot("route-attempt")
        if route_ok:
            refuse_start(client, box_id, f"pr333-a6r-start-route-{STAMP}", "A6_START_ROUTE")
            native_set(["config", "device", "unset", PROBE, "eth0", "ipv4.routes"], "A6_ROUTE_UNSET")
        else:
            print("A6_ROUTE_INJECT=REFUSED_BY_PROJECT", flush=True)
        uuid_ok = native_set(
            ["config", "set", PROBE, "volatile.uuid=00000000-0000-4000-8000-00000000a6r1"],
            "A6_UUID_SET",
        )
        snapshot("uuid-attempt")
        if uuid_ok:
            refuse_start(client, box_id, f"pr333-a6r-start-uuid-{STAMP}", "A6_START_UUID")
            native_set(["config", "set", PROBE, f"volatile.uuid={original_uuid}"], "A6_UUID_RESTORE")
        else:
            print("A6_UUID_INJECT=REFUSED_BY_NATIVE", flush=True)
        snapshot("restored")
        restored = incus("config", "get", PROBE, "volatile.uuid").strip()
        if restored != original_uuid:
            raise SystemExit(f"uuid not restored: {restored}")
        routes = subprocess.run(
            ["incus", "--project", PROJECT, "config", "device", "get", PROBE, "eth0", "ipv4.routes"],
            check=False,
            text=True,
            capture_output=True,
        )
        if (routes.stdout or "").strip():
            raise SystemExit(f"routes remained: {routes.stdout}")
        op(client, "box_start", {"box_id": box_id}, f"pr333-a6r-start-restored-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6r-ready-restored-{STAMP}",
        )
        op(client, "box_stop", {"box_id": box_id}, f"pr333-a6r-stop-clean-{STAMP}")
        op(client, "box_delete", {"box_id": box_id}, f"pr333-a6r-del-clean-{STAMP}")
        if not route_ok and not uuid_ok:
            print("PR333_A6_ROUTE_INCARNATION=PREVENTED", flush=True)
            return
        print("PR333_A6_ROUTE_INCARNATION=PASS", flush=True)


if __name__ == "__main__":
    main()
