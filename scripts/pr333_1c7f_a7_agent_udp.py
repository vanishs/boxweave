#!/usr/bin/env python3
"""Probe whether the A7 nested guest can deliver tagged UDP to the agent VM.

Destinations are the agent private addresses, which are outside the protected
outer prefixes. A failed positive control stays OPEN. This helper does not
reboot the lab, start --control-source, or send to 10.249.1.0/24.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a7.receipt"
NAME_A = "pr333-a7-a"
STAMP = "20261221x"
PORT = 19261
DESTS = ("172.30.0.2", "172.17.0.1")
TAG = "a7-guest-agent-udp"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a7")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def listed(client: LoopbackMCP) -> dict:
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


def output_text(client: LoopbackMCP, operation_id: str) -> tuple[int, str]:
    import base64

    text = ""
    exit_code = -1
    for stream in ("stdout", "stderr"):
        chunk = client.operation_output(operation_id, stream=stream)
        if chunk.get("exit_code") is not None:
            exit_code = int(chunk["exit_code"])
        piece = chunk.get("text") or ""
        if not piece and chunk.get("content_base64"):
            piece = base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
        text += piece
    return exit_code, text


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a7_agent_udp.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        row = boxes[NAME_A]
        box_id = row.get("box_id") or row.get("box_uuid")
        print("GUEST", box_id, "INTERNET", row.get("internet"), flush=True)
        op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a7-agent-on-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a7-agent-ready-{STAMP}",
        )
        send = (
            "import socket,sys\n"
            "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
            "for dest in sys.argv[1:]:\n"
            "    print('ROUTE', dest, flush=True)\n"
            "    s.sendto(b'" + TAG + "-'+dest.encode(), (dest, " + str(PORT) + "))\n"
            "    print('SENT', dest, flush=True)\n"
        )
        done = op(
            client,
            "box_exec",
            {
                "box_id": box_id,
                "argv": ["python3", "-c", send, *DESTS],
                "timeout_ms": 20000,
            },
            f"pr333-a7-agent-guest-send-{STAMP}",
        )
        code, text = output_text(client, done["operation_id"])
        print("GUEST_SEND", done["operation_id"], "exit", code, flush=True)
        print(text, flush=True)
        for dest in DESTS:
            route = subprocess.run(["ip", "-4", "route", "get", dest], capture_output=True, text=True)
            print("L1_ROUTE", dest, route.returncode, route.stdout, route.stderr, flush=True)
            subprocess.run(
                ["python3", "-c", "import socket,sys; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(b'a7-l1-agent-udp-'+sys.argv[1].encode(), (sys.argv[1], int(sys.argv[2]))); print('L1_SENT', sys.argv[1])", dest, str(PORT)],
                check=False,
            )
        op(client, "box_update", {"box_id": box_id, "internet": False}, f"pr333-a7-agent-off-{STAMP}")
    print("PR333_A7_AGENT_UDP=DONE", flush=True)


if __name__ == "__main__":
    main()
