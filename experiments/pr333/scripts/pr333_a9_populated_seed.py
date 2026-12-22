#!/usr/bin/env python3
"""Seed a published v1.7.1 lab for PR #333 populated upgrade acceptance.

Creates internet on/off Boxes, a directional grant and a later revoke,
writes guest data, and records identities. Leaves Boxes running so a
later conversion script can prove the running-Box refusal.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a9.receipt")
INVENTORY = Path("/root/pr333/a9-seed.json")
BOXES = (
    ("pr333-a9-on", True),
    ("pr333-a9-off", False),
    ("pr333-a9-grant-src", True),
    ("pr333-a9-grant-dst", True),
    ("pr333-a9-rev-src", True),
    ("pr333-a9-rev-dst", True),
)


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9")).structured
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
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def ensure_box(client: LoopbackMCP, name: str, internet: bool, key: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        print(f"A9_REUSE {name} {existing['box_id']}", flush=True)
        return existing["box_id"]
    created = op(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": "local:boxweave-ubuntu-24.04",
            "internet": internet,
            "start": True,
        },
        key,
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-v171-lab"]:
        raise SystemExit("usage: pr333_a9_populated_seed.py --exact-v171-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    if info.get("version") != "1.7.1" or info.get("commit") != "05448a92d4e7e9566dc49215b4142c944ef205e5":
        raise SystemExit(f"expected published v1.7.1, got {info}")
    token = token_from_receipt(RECEIPT)
    ids: dict[str, str] = {}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        for name, internet in BOXES:
            box_id = ensure_box(client, name, internet, f"pr333-a9-seed-create-{name}-20261220")
            ids[name] = box_id
            op(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9-seed-ready-{name}-20261220",
            )
            marker = f"pr333-a9-data-{name}"
            op(
                client,
                "box_exec",
                {
                    "box_id": box_id,
                    "argv": ["python3", "-c", f"open('/root/{marker}','w').write({marker!r})"],
                },
                f"pr333-a9-seed-data-{name}-20261220",
            )
        op(
            client,
            "box_peer_set",
            {
                "source_box_id": ids["pr333-a9-grant-src"],
                "target_box_id": ids["pr333-a9-grant-dst"],
                "allow": True,
            },
            "pr333-a9-seed-grant-20261220",
        )
        op(
            client,
            "box_peer_set",
            {
                "source_box_id": ids["pr333-a9-rev-src"],
                "target_box_id": ids["pr333-a9-rev-dst"],
                "allow": True,
            },
            "pr333-a9-seed-rev-grant-20261220",
        )
        op(
            client,
            "box_peer_set",
            {
                "source_box_id": ids["pr333-a9-rev-src"],
                "target_box_id": ids["pr333-a9-rev-dst"],
                "allow": False,
            },
            "pr333-a9-seed-rev-revoke-20261220",
        )
        inventory = {
            "boxes": ids,
            "internet": {name: internet for name, internet in BOXES},
            "grants": [
                {
                    "source": ids["pr333-a9-grant-src"],
                    "target": ids["pr333-a9-grant-dst"],
                    "allow": True,
                }
            ],
            "revoked": [
                {
                    "source": ids["pr333-a9-rev-src"],
                    "target": ids["pr333-a9-rev-dst"],
                    "allow": False,
                }
            ],
        }
        INVENTORY.write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n")
        print("A9_SEED", json.dumps(inventory, sort_keys=True), flush=True)
        print("PR333_A9_POPULATED_SEED=PASS", flush=True)


if __name__ == "__main__":
    main()
