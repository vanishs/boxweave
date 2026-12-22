#!/usr/bin/env python3
"""Independent live packet recheck after the retained A9 Peer round trip.

Uses new operation keys. Restarts HTTP only when a local probe fails.
Checks A to B allow and B to A deny. Does not grant, revoke, stop, or
change Box identity or autostart.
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
        f"pr333-a9c-live-http-probe-{suffix}-20261221q",
    )
    out = client.operation_output(probe["operation_id"])
    if int(out.get("exit_code", -1)) == 0:
        print(f"A9_HTTP_LIVE {suffix}", flush=True)
        return
    guest(client, box_id, APP, f"pr333-a9c-live-http-start-{suffix}-20261221q")
    guest(client, box_id, "import time;time.sleep(1)", f"pr333-a9c-live-http-wait-{suffix}-20261221q")
    guest(client, box_id, HTTP, f"pr333-a9c-live-http-local-{suffix}-20261221q", "127.0.0.1")
    print(f"A9_HTTP_RESTARTED {suffix}", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_retain_packets_live.py --exact-installed-lab")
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
                raise SystemExit(f"{name} is not running")
            autostart = boxes[name].get("native_options", {}).get("boot.autostart")
            if autostart not in (None, False, "false"):
                raise SystemExit(f"{name} autostart is not false")
            op(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9c-live-ready-{suffix}-20261221q",
            )
            live_http(client, box_id, suffix)
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A9_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        guest(client, a, HTTP, "pr333-a9c-live-allow-a-to-b-20261221q", ip_b)
        guest(client, b, HTTP, "pr333-a9c-live-deny-b-to-a-20261221q", ip_a, expected=7)
        done = op(
            client,
            "box_exec",
            {"box_id": a, "argv": ["cat", f"/root/{MARKER}"]},
            "pr333-a9c-live-read-marker-20261221q",
        )
        out = client.operation_output(done["operation_id"])
        text = base64.b64decode(out.get("content_base64") or "").decode()
        if MARKER not in text:
            raise SystemExit("data marker missing after round trip")
        print("PR333_A9_RETAIN_PACKETS_LIVE=PASS", flush=True)


if __name__ == "__main__":
    main()
