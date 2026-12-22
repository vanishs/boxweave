#!/usr/bin/env python3
"""Recheck retained A9 Peer, revoke and Shares after the ID round trip.

Starts the four retained Boxes if needed, restarts HTTP only when a live
local probe fails, then checks grant allow/deny, revoke deny, data marker
and Shares readback. Does not grant, revoke, or change Box identity.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import APP, HTTP, guest, instance_ipv4, listed_boxes, op  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
INVENTORY = Path("/root/pr333/a9-retain-shares.json")
MARKER = "pr333-a9-retain-shares"
SHARE_NAME = "pr333-a9-share.txt"
SHARE_BODY = "pr333-a9-share"
STAMP = "20261221p"
NAMES = (
    "pr333-a9s-ga",
    "pr333-a9s-gb",
    "pr333-a9s-ra",
    "pr333-a9s-rb",
)


def live_http(client: LoopbackMCP, box_id: str, suffix: str) -> None:
    probe = op(
        client,
        "box_exec",
        {"box_id": box_id, "argv": ["python3", "-c", HTTP, "127.0.0.1"]},
        f"pr333-a9s-http-probe-{suffix}-{STAMP}",
    )
    out = client.operation_output(probe["operation_id"])
    if int(out.get("exit_code", -1)) == 0:
        print(f"A9_HTTP_LIVE {suffix}", flush=True)
        return
    guest(client, box_id, APP, f"pr333-a9s-http-start-{suffix}-{STAMP}")
    guest(client, box_id, "import time;time.sleep(1)", f"pr333-a9s-http-wait-{suffix}-{STAMP}")
    guest(client, box_id, HTTP, f"pr333-a9s-http-local-{suffix}-{STAMP}", "127.0.0.1")
    print(f"A9_HTTP_RESTARTED {suffix}", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_retain_shares_packets.py --exact-installed-lab")
    saved = json.loads(INVENTORY.read_text())
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        ids = {}
        for name in NAMES:
            current = boxes[name]["box_id"]
            if current != saved["boxes"][name]:
                raise SystemExit(f"UUID changed after round trip: {name}")
            ids[name] = current
            state = str(boxes[name].get("native_state") or boxes[name].get("state") or "").lower()
            if state != "running":
                op(client, "box_start", {"box_id": current}, f"pr333-a9s-pkt-start-{name}-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": current, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9s-pkt-ready-{name}-{STAMP}",
            )
            live_http(client, current, name[-2:])
        ip = {name: instance_ipv4(name) for name in NAMES}
        print("A9_ADDR", json.dumps(ip, sort_keys=True), flush=True)
        guest(client, ids["pr333-a9s-ga"], HTTP, f"pr333-a9s-allow-ga-gb-{STAMP}", ip["pr333-a9s-gb"])
        guest(client, ids["pr333-a9s-gb"], HTTP, f"pr333-a9s-deny-gb-ga-{STAMP}", ip["pr333-a9s-ga"], expected=7)
        guest(client, ids["pr333-a9s-ra"], HTTP, f"pr333-a9s-deny-ra-rb-{STAMP}", ip["pr333-a9s-rb"], expected=7)
        guest(client, ids["pr333-a9s-rb"], HTTP, f"pr333-a9s-deny-rb-ra-{STAMP}", ip["pr333-a9s-ra"], expected=7)
        marker = op(
            client,
            "box_exec",
            {"box_id": ids["pr333-a9s-ga"], "argv": ["cat", f"/root/{MARKER}"]},
            f"pr333-a9s-read-marker-{STAMP}",
        )
        marker_out = client.operation_output(marker["operation_id"])
        marker_text = base64.b64decode(marker_out.get("content_base64") or "").decode()
        if MARKER not in marker_text:
            raise SystemExit("data marker missing after round trip")
        share = op(
            client,
            "box_exec",
            {"box_id": ids["pr333-a9s-ga"], "argv": ["cat", f"/mnt/shares/{SHARE_NAME}"]},
            f"pr333-a9s-read-share-{STAMP}",
        )
        share_out = client.operation_output(share["operation_id"])
        share_text = base64.b64decode(share_out.get("content_base64") or "").decode()
        if SHARE_BODY not in share_text:
            raise SystemExit("Shares content missing after round trip")
        print("PR333_A9_RETAIN_SHARES_PACKETS=PASS", flush=True)


if __name__ == "__main__":
    main()
