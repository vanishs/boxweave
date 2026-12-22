#!/usr/bin/env python3
"""PR #333 A6 unexpected bridge port refusal on the d1f5cb76 installed lab.

Adds a foreign veth to the owned bridge, requires Create to refuse before
a Box appears, removes the port, then proves Create succeeds. Separately
creates an unrelated Incus project and requires an existing Box restart to
remain usable. Pins the d1f5cb76 candidate. Does not change project VLAN
policy or print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
BRIDGE = "incusbr-1001"
FOREIGN = "pr333fx0"
FOREIGN_PEER = "pr333fx1"
KEEP_NAME = "pr333-d1f5-a6-keep"
PROBE_NAME = "pr333-d1f5-a6-probe"
CHURN_PROJECT = "pr333-unrelated"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5a6p"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A6_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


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


def ports() -> list[str]:
    return sorted(os.listdir(f"/sys/class/net/{BRIDGE}/brif"))


def add_foreign() -> None:
    subprocess.run(["ip", "link", "del", FOREIGN], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call(["ip", "link", "add", FOREIGN, "type", "veth", "peer", "name", FOREIGN_PEER])
    subprocess.check_call(["ip", "link", "set", FOREIGN, "master", BRIDGE])
    subprocess.check_call(["ip", "link", "set", FOREIGN, "up"])
    subprocess.check_call(["ip", "link", "set", FOREIGN_PEER, "up"])


def remove_foreign() -> None:
    subprocess.run(["ip", "link", "del", FOREIGN], check=False)


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def ensure_keep(client: LoopbackMCP) -> str:
    boxes = listed_boxes(client)
    if KEEP_NAME in boxes:
        raise SystemExit("keep probe already exists; refuse recreate")
    created = op(
        client,
        "box_create",
        {
            "name": KEEP_NAME,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": False,
            "start": True,
        },
        f"pr333-a6p-keep-create-{STAMP}",
    )
    keep_id = created.get("box_uuid") or created.get("box_id") or box_id(listed_boxes(client)[KEEP_NAME])
    op(
        client,
        "box_wait_ready",
        {"box_id": keep_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a6p-keep-ready-{STAMP}",
    )
    return keep_id


def cleanup_named(client: LoopbackMCP, name: str, stamp: str) -> None:
    boxes = listed_boxes(client)
    if name not in boxes:
        return
    probe_id = box_id(boxes[name])
    status = (boxes[name].get("status") or boxes[name].get("native_state") or "").lower()
    if status == "running":
        op(client, "box_stop", {"box_id": probe_id}, f"pr333-a6p-stop-{stamp}")
    op(client, "box_delete", {"box_id": probe_id}, f"pr333-a6p-del-{stamp}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a6_unexpected_port.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    print("A6_PORTS_BEFORE", ports(), flush=True)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        keep_id = ensure_keep(client)
        print("A6_KEEP_ID", keep_id, flush=True)
        if PROBE_NAME in listed_boxes(client):
            raise SystemExit("probe already exists; refuse recreate")
        add_foreign()
        try:
            during = ports()
            print("A6_PORTS_FOREIGN", during, flush=True)
            if FOREIGN not in during:
                raise SystemExit("foreign port was not attached")
            refused = False
            try:
                reply = client.call(
                    "box_create",
                    {
                        "name": PROBE_NAME,
                        "cpu": 1,
                        "memory_mib": 512,
                        "disk_gib": 4,
                        "image": IMAGE,
                        "internet": False,
                        "start": True,
                        "idempotency_key": f"pr333-a6p-create-foreign-{STAMP}",
                        "work_ref": "pr333-a6",
                        "agent_ref": "pr333-owner",
                    },
                ).structured
                done = client.poll_operation(reply["operation_id"], seconds=180)
                print("A6_CREATE_FOREIGN", done["operation_id"], done["state"], done.get("error_class"), flush=True)
                if done["state"] == "SUCCEEDED":
                    raise SystemExit("create succeeded while a foreign bridge port was present")
                refused = True
            except MCPToolError as exc:
                print("A6_CREATE_REFUSED", type(exc).__name__, str(exc)[:300], flush=True)
                refused = True
            boxes = listed_boxes(client)
            if PROBE_NAME in boxes:
                raise SystemExit(f"probe Box appeared after foreign-port create: {boxes[PROBE_NAME]}")
            if not refused:
                raise SystemExit("create was not refused")
        finally:
            remove_foreign()
        after = ports()
        print("A6_PORTS_AFTER", after, flush=True)
        if FOREIGN in after:
            raise SystemExit("foreign port remained after cleanup")
        created = op(
            client,
            "box_create",
            {
                "name": PROBE_NAME,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": False,
                "start": True,
            },
            f"pr333-a6p-create-clean-{STAMP}",
        )
        probe_id = created.get("box_uuid") or created.get("box_id") or box_id(listed_boxes(client)[PROBE_NAME])
        op(
            client,
            "box_wait_ready",
            {"box_id": probe_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a6p-ready-clean-{STAMP}",
        )
        subprocess.run(["incus", "project", "delete", CHURN_PROJECT], check=False)
        subprocess.check_call(["incus", "project", "create", CHURN_PROJECT])
        try:
            op(client, "box_start", {"box_id": keep_id, "mode": "restart"}, f"pr333-a6p-restart-keep-churn-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": keep_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a6p-ready-keep-churn-{STAMP}",
            )
        finally:
            subprocess.run(["incus", "project", "delete", CHURN_PROJECT], check=False)
        cleanup_named(client, PROBE_NAME, f"probe-{STAMP}")
        cleanup_named(client, KEEP_NAME, f"keep-{STAMP}")
        print("PR333_A6_UNEXPECTED_PORT=PASS", flush=True)


if __name__ == "__main__":
    main()
