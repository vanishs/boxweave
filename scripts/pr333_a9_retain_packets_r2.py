#!/usr/bin/env python3
"""Recheck retained A9 Peer packets after restarting live HTTP.

The first post-upgrade packet helper reused pre-stop HTTP operation keys,
so it did not restart guest listeners. This run uses new keys, starts
HTTP only when a live local probe fails, then checks A to B allow and
B to A deny. Does not grant, revoke, or change Box identity.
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
INVENTORY = Path("/root/pr333/a9-retain.json")
NAME_A = "pr333-a9c-a"
NAME_B = "pr333-a9c-b"
MARKER = "pr333-a9-retain-peer"


def live_http(client: LoopbackMCP, box_id: str, suffix: str) -> None:
    probe = op(
        client,
        "box_exec",
        {"box_id": box_id, "argv": ["python3", "-c", HTTP, "127.0.0.1"]},
        f"pr333-a9c-r2-http-probe-{suffix}-20261221",
    )
    out = client.operation_output(probe["operation_id"])
    if int(out.get("exit_code", -1)) == 0:
        print(f"A9_HTTP_LIVE {suffix}", flush=True)
        return
    guest(client, box_id, APP, f"pr333-a9c-r2-http-start-{suffix}-20261221")
    guest(client, box_id, "import time;time.sleep(1)", f"pr333-a9c-r2-http-wait-{suffix}-20261221")
    guest(client, box_id, HTTP, f"pr333-a9c-r2-http-local-{suffix}-20261221", "127.0.0.1")
    print(f"A9_HTTP_RESTARTED {suffix}", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_retain_packets_r2.py --exact-installed-lab")
    saved = json.loads(INVENTORY.read_text())
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        if a != saved["a"] or b != saved["b"]:
            raise SystemExit("UUID changed after round trip")
        for suffix, box_id, name in (("a", a, NAME_A), ("b", b, NAME_B)):
            state = str(boxes[name].get("native_state") or boxes[name].get("state") or "").lower()
            if state != "running":
                op(client, "box_start", {"box_id": box_id}, f"pr333-a9c-r2-start-{suffix}-20261221")
            op(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9c-r2-ready-{suffix}-20261221",
            )
            live_http(client, box_id, suffix)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A9_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        guest(client, a, HTTP, "pr333-a9c-r2-allow-a-to-b-20261221", ip_b)
        guest(client, b, HTTP, "pr333-a9c-r2-deny-b-to-a-20261221", ip_a, expected=7)
        done = op(
            client,
            "box_exec",
            {"box_id": a, "argv": ["cat", f"/root/{MARKER}"]},
            "pr333-a9c-r2-read-marker-20261221",
        )
        out = client.operation_output(done["operation_id"])
        text = base64.b64decode(out.get("content_base64") or "").decode()
        if MARKER not in text:
            raise SystemExit("data marker missing after round trip")
        print("PR333_A9_RETAIN_PACKETS=PASS", flush=True)


if __name__ == "__main__":
    main()
