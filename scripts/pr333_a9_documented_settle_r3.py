#!/usr/bin/env python3
"""Finish documented v1.7.1 settle after Forward delete used the wrong args.

v1.7.1 endpoint_forward_delete accepts only forward_id. The dedicated pair
already has the grant revoked; this helper deletes the remaining Forward,
then ordinary autostart-off and stop. Does not recreate claims, call Incus
stop, edit the ledger, or touch preserved A9m fixtures.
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

RECEIPT = Path("/root/pr333/a9.receipt")
SRC = "pr333-a9s-src"
DST = "pr333-a9s-dst"
SRC_ID = "35cde5ef-6520-4afb-9507-67cc20833cd8"
DST_ID = "7e8f18ac-5e9b-4134-a758-300f40da4b10"
FWD_ID = "8975896574de04d5d5c13240690ea69d"
STAMP = "20261220s3"


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9s3")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def snapshot(client: LoopbackMCP, box_id: str) -> dict:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
    box = got.get("box") or got
    sections = got.get("sections") or {}
    return {
        "box_id": box.get("box_id") or box_id,
        "name": box.get("name"),
        "native_state": box.get("native_state"),
        "autostart": (box.get("native_options") or {}).get("boot.autostart"),
        "peers": (sections.get("peers") or {}).get("data"),
        "forwards": (sections.get("forwards") or {}).get("data"),
    }


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_documented_settle_r3.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9S3_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("version") != "1.7.1":
        raise SystemExit("documented settle requires installed v1.7.1")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        before = {SRC: snapshot(client, SRC_ID), DST: snapshot(client, DST_ID)}
        print("A9S3_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        forwards = before[SRC].get("forwards") or []
        live = [row for row in forwards if isinstance(row, dict) and row.get("forward_id") == FWD_ID]
        if len(live) != 1 or live[0].get("state") != "CONFIRMED":
            raise SystemExit(f"expected remaining confirmed Forward {FWD_ID}: {forwards}")
        succeed(
            client,
            "endpoint_forward_delete",
            {"forward_id": FWD_ID},
            f"pr333-a9s3-forward-delete-{STAMP}",
        )
        mid = {SRC: snapshot(client, SRC_ID), DST: snapshot(client, DST_ID)}
        print("A9S3_SETTLED", json.dumps(mid, sort_keys=True, default=str), flush=True)
        remaining = mid[SRC].get("forwards") or []
        if remaining:
            raise SystemExit(f"Forward remained after delete: {remaining}")
        for name, box_id in ((SRC, SRC_ID), (DST, DST_ID)):
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": False},
                f"pr333-a9s3-autostart-off-{name}-{STAMP}",
            )
            succeed(
                client,
                "box_stop",
                {"box_id": box_id, "timeout_seconds": 30},
                f"pr333-a9s3-stop-settled-{name}-{STAMP}",
            )
        after = {SRC: snapshot(client, SRC_ID), DST: snapshot(client, DST_ID)}
        print("A9S3_AFTER", json.dumps(after, sort_keys=True, default=str), flush=True)
        for name, row in after.items():
            if row.get("native_state") != "Stopped" or row.get("autostart") != "false":
                raise SystemExit(f"{name} not stopped with autostart false after documented settle")
        print("PR333_A9_DOCUMENTED_SETTLE=PASS", flush=True)


if __name__ == "__main__":
    main()
