#!/usr/bin/env python3
"""PR #333 A9 retained-ID seed with Shares and revoked Peer controls.

Creates four autostart-off Boxes, records a confirmed directional Peer,
a later revoke pair, guest data, and Host Shares on the grant source.
Stops through ordinary MCP. Does not start, update or revoke on a later
legacy leg. Does not print tokens.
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
from pr333_a2_isolation_v4 import ensure_http  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a9.receipt")
WORK = Path("/root/pr333/a9-ledger")
INVENTORY = Path("/root/pr333/a9-retain-shares.json")
IMAGE = "boxweave-ubuntu-24.04"
MARKER = "pr333-a9-retain-shares"
SHARE_NAME = "pr333-a9-share.txt"
SHARE_BODY = "pr333-a9-share\n"
STAMP = "20261221s"
NAMES = (
    "pr333-a9s-ga",
    "pr333-a9s-gb",
    "pr333-a9s-ra",
    "pr333-a9s-rb",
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


def ensure_box(client: LoopbackMCP, name: str) -> str:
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
            "image": IMAGE,
            "internet": False,
            "start": False,
            "boot.autostart": False,
        },
        f"pr333-a9s-create-{name}-{STAMP}",
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def start_ready(client: LoopbackMCP, box_id: str, name: str) -> None:
    current = listed_boxes(client)
    state = str((current.get(name) or {}).get("native_state") or (current.get(name) or {}).get("state") or "")
    if state.lower() != "running":
        op(client, "box_start", {"box_id": box_id}, f"pr333-a9s-start-{name}-{STAMP}")
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a9s-ready-{name}-{STAMP}",
    )


def capture(name: str) -> None:
    WORK.mkdir(mode=0o700, exist_ok=True)
    path = WORK / f"{name}.json"
    if path.exists():
        raise SystemExit(f"checkpoint already exists: {path}")
    raw = subprocess.check_output(
        ["python3", "/root/pr333/lan_ledger_check.py", "capture", PROJECT],
        text=True,
    )
    path.write_text(raw)
    os.chmod(path, 0o600)
    print(f"A9_LEDGER_CAPTURE {name} {path}", flush=True)


def publish_share(box_id: str) -> Path:
    root = Path(f"/var/lib/boxweave/shares/input/{box_id}")
    root.mkdir(parents=True, exist_ok=True)
    path = root / SHARE_NAME
    path.write_text(SHARE_BODY)
    os.chmod(path, 0o644)
    return path


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] not in (
        ["--exact-installed-lab"],
        ["--exact-installed-lab", "seed"],
        ["--exact-installed-lab", "stop"],
    ):
        raise SystemExit("usage: pr333_a9_retain_shares.py --exact-installed-lab [seed|stop]")
    action = sys.argv[2] if len(sys.argv) == 3 else "seed"
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if action == "seed":
            ids = {name: ensure_box(client, name) for name in NAMES}
            for name in NAMES:
                start_ready(client, ids[name], name)
            for name in NAMES:
                ensure_http(client, ids[name], name[-2:])
            grant = op(
                client,
                "box_peer_set",
                {"source_box_id": ids["pr333-a9s-ga"], "target_box_id": ids["pr333-a9s-gb"], "allow": True},
                f"pr333-a9s-grant-ga-gb-{STAMP}",
            )
            op(
                client,
                "box_peer_set",
                {"source_box_id": ids["pr333-a9s-ra"], "target_box_id": ids["pr333-a9s-rb"], "allow": True},
                f"pr333-a9s-grant-ra-rb-{STAMP}",
            )
            revoke = op(
                client,
                "box_peer_set",
                {"source_box_id": ids["pr333-a9s-ra"], "target_box_id": ids["pr333-a9s-rb"], "allow": False},
                f"pr333-a9s-revoke-ra-rb-{STAMP}",
            )
            op(
                client,
                "box_exec",
                {
                    "box_id": ids["pr333-a9s-ga"],
                    "argv": ["sh", "-c", f"printf '%s\\n' {MARKER} > /root/{MARKER}"],
                },
                f"pr333-a9s-marker-{STAMP}",
            )
            share = publish_share(ids["pr333-a9s-ga"])
            boxes = listed_boxes(client)
            INVENTORY.write_text(
                json.dumps(
                    {
                        "boxes": {name: boxes[name]["box_id"] for name in NAMES},
                        "grant": grant["operation_id"],
                        "revoke": revoke["operation_id"],
                        "marker": MARKER,
                        "share_path": str(share),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            os.chmod(INVENTORY, 0o600)
            capture("before")
            print("PR333_A9_RETAIN_SHARES_SEED=PASS", flush=True)
            return
        boxes = listed_boxes(client)
        for name in NAMES:
            box = boxes[name]
            state = str(box.get("native_state") or box.get("state") or "").lower()
            if state == "running":
                op(client, "box_stop", {"box_id": box["box_id"]}, f"pr333-a9s-stop-{name}-{STAMP}")
        capture("stopped")
        print("PR333_A9_RETAIN_SHARES_STOP=PASS", flush=True)


if __name__ == "__main__":
    main()
