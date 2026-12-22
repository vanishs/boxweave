#!/usr/bin/env python3
"""PR #333 A9 historical v1.7.1 runtime without blocking Peer/Forward claims.

Creates two autostart-off Boxes, writes a data marker, starts HTTP, proves
default isolation, then stops. Later candidate checks reuse the same UUIDs.
Does not grant Peer or create Forward. Does not print tokens.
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
from pr333_a2_isolation_v4 import APP, HTTP, guest, instance_ipv4, listed_boxes, op  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
INVENTORY = Path("/root/pr333/a9-hist.json")
NAME_A = "pr333-a9h-a"
NAME_B = "pr333-a9h-b"
IMAGE = "boxweave-ubuntu-24.04"
MARKER = "pr333-a9-hist-runtime"
STAMP = "20261221h"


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
        f"pr333-a9h-create-{name}-{STAMP}",
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    if not box_id:
        raise SystemExit(f"create {name} missing box id")
    return box_id


def live_http(client: LoopbackMCP, box_id: str, suffix: str) -> None:
    probe = op(
        client,
        "box_exec",
        {"box_id": box_id, "argv": ["python3", "-c", HTTP, "127.0.0.1"]},
        f"pr333-a9h-http-probe-{suffix}-{STAMP}",
    )
    out = client.operation_output(probe["operation_id"])
    if int(out.get("exit_code", -1)) == 0:
        return
    guest(client, box_id, APP, f"pr333-a9h-http-start-{suffix}-{STAMP}")
    guest(client, box_id, "import time;time.sleep(1)", f"pr333-a9h-http-wait-{suffix}-{STAMP}")
    guest(client, box_id, HTTP, f"pr333-a9h-http-local-{suffix}-{STAMP}", "127.0.0.1")


def start_ready(client: LoopbackMCP, box_id: str, name: str) -> None:
    boxes = listed_boxes(client)
    state = str((boxes.get(name) or {}).get("native_state") or "").lower()
    if state != "running":
        op(client, "box_start", {"box_id": box_id}, f"pr333-a9h-start-{name}-{STAMP}")
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a9h-ready-{name}-{STAMP}",
    )


def packets(client: LoopbackMCP, a: str, b: str) -> None:
    start_ready(client, a, NAME_A)
    start_ready(client, b, NAME_B)
    live_http(client, a, "a")
    live_http(client, b, "b")
    ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
    print(f"A9H_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
    guest(client, a, HTTP, f"pr333-a9h-deny-a-to-b-{STAMP}", ip_b, expected=7)
    guest(client, b, HTTP, f"pr333-a9h-deny-b-to-a-{STAMP}", ip_a, expected=7)
    guest(client, a, HTTP, f"pr333-a9h-local-a-{STAMP}", "127.0.0.1")
    guest(client, b, HTTP, f"pr333-a9h-local-b-{STAMP}", "127.0.0.1")


def main() -> None:
    global STAMP
    if os.geteuid() != 0 or sys.argv[1] != "--exact-installed-lab" or len(sys.argv) not in (3, 4):
        raise SystemExit("usage: pr333_a9_hist_runtime.py --exact-installed-lab [STAMP] seed|packets|stop")
    if len(sys.argv) == 4:
        STAMP = sys.argv[2]
        action = sys.argv[3]
    else:
        action = sys.argv[2]
    if action not in {"seed", "packets", "stop"}:
        raise SystemExit("action must be seed, packets or stop")
    if not STAMP.replace("-", "").isalnum() or len(STAMP) > 32:
        raise SystemExit("STAMP must be a short alphanumeric token")
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if action == "seed":
            a = ensure_box(client, NAME_A)
            b = ensure_box(client, NAME_B)
            packets(client, a, b)
            op(
                client,
                "box_exec",
                {"box_id": a, "argv": ["sh", "-c", f"printf '%s\\n' {MARKER} > /root/{MARKER}"]},
                f"pr333-a9h-marker-{STAMP}",
            )
            boxes = listed_boxes(client)
            INVENTORY.write_text(
                json.dumps(
                    {
                        "a": boxes[NAME_A]["box_id"],
                        "b": boxes[NAME_B]["box_id"],
                        "marker": MARKER,
                        "seed_version": info.get("version"),
                        "seed_commit": info.get("commit"),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            os.chmod(INVENTORY, 0o600)
            print("PR333_A9_HIST_SEED=PASS", flush=True)
            return
        saved = json.loads(INVENTORY.read_text())
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        if a != saved["a"] or b != saved["b"]:
            raise SystemExit("historical runtime UUID changed")
        if action == "packets":
            packets(client, a, b)
            done = op(
                client,
                "box_exec",
                {"box_id": a, "argv": ["cat", f"/root/{MARKER}"]},
                f"pr333-a9h-read-marker-{STAMP}",
            )
            out = client.operation_output(done["operation_id"])
            text = (out.get("text") or "")
            if not text and out.get("content_base64"):
                import base64

                text = base64.b64decode(out["content_base64"]).decode()
            if MARKER not in text:
                raise SystemExit("historical data marker missing")
            print(f"PR333_A9_HIST_PACKETS=PASS version={info.get('version')}", flush=True)
            return
        for name, box_id in ((NAME_A, a), (NAME_B, b)):
            state = str(boxes[name].get("native_state") or "").lower()
            if state == "running":
                op(client, "box_stop", {"box_id": box_id}, f"pr333-a9h-stop-{name}-{STAMP}")
        print("PR333_A9_HIST_STOP=PASS", flush=True)


if __name__ == "__main__":
    main()
