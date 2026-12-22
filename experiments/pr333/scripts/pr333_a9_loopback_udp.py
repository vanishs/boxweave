#!/usr/bin/env python3
"""PR #333 A9 independent UDP loopback Forward retention.

Uses a separate autostart-off Box. Creates a guest UDP echo, publishes Host
loopback UDP, proves the echo, stops, verifies listener absence and CONFIRMED
identity, starts again and proves the same echo. Does not share the TCP fixture.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a9.receipt")
INVENTORY = Path("/root/pr333/a9-loopback-udp.json")
NAME = "pr333-a9-udp"
IMAGE = "boxweave-ubuntu-24.04"
MARKER = b"PR333-A9-944D-UDP"
LISTEN = 18212
GUEST = 18213
STAMP = "20261221944dudp"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9-udp")).structured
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


def start_echo(client: LoopbackMCP, box_id: str, key: str) -> None:
    op(
        client,
        "box_exec",
        {
            "box_id": box_id,
            "argv": [
                "python3",
                "-c",
                "import socket,subprocess,sys\n"
                f"port={GUEST}\n"
                "s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)\n"
                "try:\n"
                "    s.bind(('127.0.0.1',port))\n"
                "except OSError:\n"
                "    raise SystemExit(0)\n"
                "s.close()\n"
                "subprocess.Popen([sys.executable,'-c',"
                "'import socket\\n"
                f"s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind((\\\"127.0.0.1\\\",{GUEST}))\\n"
                "while True:\\n"
                " d,a=s.recvfrom(2048);s.sendto(d,a)'],"
                "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,"
                "stderr=subprocess.DEVNULL,start_new_session=True)\n",
            ],
            "timeout_ms": 15000,
        },
        key,
    )


def echo_once() -> bytes:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(3)
    try:
        sock.sendto(MARKER, ("127.0.0.1", LISTEN))
        data, _ = sock.recvfrom(2048)
        return data
    finally:
        sock.close()


def udp_listener_present() -> bool:
    rows = subprocess.check_output(["ss", "-H", "-lun", f"sport = :{LISTEN}"], text=True)
    return bool(rows.strip())


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_loopback_udp.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if listed_boxes(client).get(NAME):
            raise SystemExit("UDP fixture already exists")
        created = op(
            client,
            "box_create",
            {
                "name": NAME,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": False,
                "start": False,
                "boot.autostart": False,
            },
            f"pr333-a9-udp-create-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id")
        op(client, "box_start", {"box_id": box_id}, f"pr333-a9-udp-start-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a9-udp-ready-{STAMP}",
        )
        start_echo(client, box_id, f"pr333-a9-udp-echo-{STAMP}")
        created_fwd = op(
            client,
            "endpoint_forward_create",
            {
                "box_id": box_id,
                "endpoints": {
                    "listen": {"type": "udp", "address": "127.0.0.1", "port": LISTEN},
                    "connect": {"type": "udp", "port": GUEST},
                },
            },
            f"pr333-a9-udp-fwd-{STAMP}",
        )
        forward_id = created_fwd["operation_id"]
        got = echo_once()
        if got != MARKER:
            raise SystemExit(f"UDP echo mismatch {got!r}")
        print("A9_UDP_ECHO_BEFORE", got.decode(), flush=True)
        op(client, "box_stop", {"box_id": box_id, "timeout_seconds": 60}, f"pr333-a9-udp-stop-{STAMP}")
        if udp_listener_present():
            raise SystemExit("UDP listener still present after stop")
        forwards = client.call("endpoint_forward_list", {"box_id": box_id}).structured.get("forwards") or []
        if len(forwards) != 1 or forwards[0].get("forward_id") != forward_id or forwards[0].get("state") != "CONFIRMED":
            raise SystemExit(f"UDP Forward identity changed: {forwards!r}")
        op(client, "box_start", {"box_id": box_id}, f"pr333-a9-udp-restart-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a9-udp-reready-{STAMP}",
        )
        start_echo(client, box_id, f"pr333-a9-udp-reecho-{STAMP}")
        got = echo_once()
        if got != MARKER:
            raise SystemExit(f"UDP echo mismatch after start {got!r}")
        INVENTORY.write_text(json.dumps({"box_id": box_id, "forward_id": forward_id}, sort_keys=True) + "\n")
        os.chmod(INVENTORY, 0o600)
        print(f"PR333_A9_LOOPBACK_UDP=PASS uuid={box_id} forward={forward_id}", flush=True)


if __name__ == "__main__":
    main()
