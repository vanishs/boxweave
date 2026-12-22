#!/usr/bin/env python3
"""Continue documented v1.7.1 settle after the first helper missed raw codes.

Reuses the dedicated pr333-a9s pair left Running with live claims. Captures
raw stop refusal via client._request, then revokes the grant and deletes the
Forward with installed MCP tools. After settlement, ordinary autostart-off
and stop must succeed. Does not call Incus stop, edit the ledger, or touch
the preserved A9m fixtures.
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
STAMP = "20261220s2"
LISTEN = 18193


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


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9s2")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def raw_call(client: LoopbackMCP, name: str, args: dict) -> dict:
    result = client._request("tools/call", {"name": name, "arguments": args})
    body = ((result.get("_meta") or {}).get("io.boxweave.error") or {})
    content = result.get("content") or []
    text = ""
    if content and isinstance(content[0], dict):
        text = str(content[0].get("text") or "")[:240]
    rec = {
        "tool": name,
        "is_error": result.get("isError") is True,
        "code": body.get("code"),
        "category": body.get("category"),
        "admission": body.get("admission"),
        "message": (body.get("message") or text)[:240],
    }
    print("A9S2_RAW", json.dumps(rec, sort_keys=True), flush=True)
    return rec


def snapshot(client: LoopbackMCP, box_id: str) -> dict:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers", "forwards"]}).structured
    box = got.get("box") or got
    sections = got.get("sections") or {}
    return {
        "box_id": box.get("box_id") or box_id,
        "name": box.get("name"),
        "native_state": box.get("native_state"),
        "autostart": (box.get("native_options") or {}).get("boot.autostart"),
        "peers": (sections.get("peers") or {}).get("data") or got.get("peers") or box.get("peers"),
        "forwards": (sections.get("forwards") or {}).get("data") or got.get("forwards") or box.get("forwards"),
    }


def forward_id(row: dict) -> str:
    forwards = row.get("forwards") or []
    if isinstance(forwards, dict):
        forwards = forwards.get("items") or forwards.get("forwards") or forwards.get("data") or []
    for item in forwards:
        if not isinstance(item, dict):
            continue
        listen = item.get("listen") or item.get("endpoints", {}).get("listen") or {}
        port = listen.get("port") if isinstance(listen, dict) else None
        if port == LISTEN or item.get("state") in ("CONFIRMED", "ACTIVE", None):
            fid = item.get("forward_id") or item.get("id")
            if fid:
                return str(fid)
    raise SystemExit(f"forward id missing: {row}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_documented_settle_r2.py --exact-installed-lab")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A9S2_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("version") != "1.7.1":
        raise SystemExit("documented settle requires installed v1.7.1")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if boxes.get(SRC, {}).get("box_id") != SRC_ID or boxes.get(DST, {}).get("box_id") != DST_ID:
            raise SystemExit("dedicated settle pair identity changed")
        before = {SRC: snapshot(client, SRC_ID), DST: snapshot(client, DST_ID)}
        print("A9S2_BEFORE", json.dumps(before, sort_keys=True, default=str), flush=True)
        for name, box_id in ((SRC, SRC_ID), (DST, DST_ID)):
            rec = raw_call(
                client,
                "box_stop",
                {
                    "box_id": box_id,
                    "timeout_seconds": 30,
                    "idempotency_key": f"pr333-a9s2-stop-live-{name}-{STAMP}",
                    "work_ref": "pr333-a9s2",
                },
            )
            if rec.get("is_error") is not True or rec.get("code") != "DEPENDENCY_REVIEW_REQUIRED":
                raise SystemExit(f"{name} live stop was not DEPENDENCY_REVIEW_REQUIRED: {rec}")
            after = snapshot(client, box_id)
            if after.get("native_state") != "Running" or after.get("autostart") != "true":
                raise SystemExit(f"{name} changed during refused stop: {after}")
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": SRC_ID, "target_box_id": DST_ID, "allow": False},
            f"pr333-a9s2-revoke-{STAMP}",
        )
        fid = forward_id(snapshot(client, SRC_ID))
        print("A9S2_FORWARD", fid, flush=True)
        succeed(
            client,
            "endpoint_forward_delete",
            {"box_id": SRC_ID, "forward_id": fid},
            f"pr333-a9s2-forward-delete-{STAMP}",
        )
        mid = {SRC: snapshot(client, SRC_ID), DST: snapshot(client, DST_ID)}
        print("A9S2_SETTLED", json.dumps(mid, sort_keys=True, default=str), flush=True)
        for name, box_id in ((SRC, SRC_ID), (DST, DST_ID)):
            succeed(
                client,
                "box_update",
                {"box_id": box_id, "boot.autostart": False},
                f"pr333-a9s2-autostart-off-{name}-{STAMP}",
            )
            succeed(
                client,
                "box_stop",
                {"box_id": box_id, "timeout_seconds": 30},
                f"pr333-a9s2-stop-settled-{name}-{STAMP}",
            )
        after = {SRC: snapshot(client, SRC_ID), DST: snapshot(client, DST_ID)}
        print("A9S2_AFTER", json.dumps(after, sort_keys=True, default=str), flush=True)
        for name, row in after.items():
            if row.get("native_state") != "Stopped" or row.get("autostart") != "false":
                raise SystemExit(f"{name} not stopped with autostart false after documented settle")
        print("PR333_A9_DOCUMENTED_SETTLE=PASS", flush=True)


if __name__ == "__main__":
    main()
