#!/usr/bin/env python3
"""Probe A7 nested-guest UDP destinations with Internet temporarily enabled.

Sends one tagged datagram to each destination, records route lookups, then
restores the denied Internet policy. Does not reboot the lab or change
protected prefixes.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a7.receipt"
NAME_A = "pr333-a7-a"
STAMP = "20261221d"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a7")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def listed_boxes(client: LoopbackMCP) -> dict:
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


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def guest_exec(client: LoopbackMCP, ident: str, argv: list[str], key: str) -> dict:
    done = op(
        client,
        "box_exec",
        {"box_id": ident, "argv": argv, "timeout_ms": 15000},
        key,
    )
    output = client.call(
        "operation_output_get",
        {"operation_id": done["operation_id"], "stream": "both"},
    ).structured
    stdout = ""
    stderr = ""
    for stream in output.get("streams") or []:
        text = stream.get("content_text")
        if text is None and stream.get("content_base64"):
            import base64

            text = base64.b64decode(stream["content_base64"]).decode("utf-8", "replace")
        if stream.get("stream") == "stdout":
            stdout = text or ""
        elif stream.get("stream") == "stderr":
            stderr = text or ""
    print("GUEST_STDOUT", stdout, end="" if stdout.endswith("\n") else "\n", flush=True)
    if stderr:
        print("GUEST_STDERR", stderr, end="" if stderr.endswith("\n") else "\n", flush=True)
    print("GUEST_EXIT", done.get("guest_exit_code"), flush=True)
    return done


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 3 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit(
            "usage: pr333_a7_guest_udp_probe.py --exact-installed-lab IP:PORT [IP:PORT ...]"
        )
    dests = sys.argv[2:]
    token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token_from_receipt(RECEIPT), allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        if NAME_A not in boxes:
            raise SystemExit("pr333-a7-a missing")
        ident = box_id(boxes[NAME_A])
        print("A7_A", ident, flush=True)
        op(client, "box_update", {"box_id": ident, "internet": True}, f"pr333-a7-probe-inet-on-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a7-probe-ready-on-{STAMP}",
        )
        try:
            script = (
                "import socket,subprocess,sys\n"
                "dests=sys.argv[1:]\n"
                "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
                "for item in dests:\n"
                "    ip,port=item.rsplit(':',1)\n"
                "    route=subprocess.run(['ip','-4','route','get',ip],text=True,capture_output=True)\n"
                "    print('ROUTE', ip, route.returncode, (route.stdout or route.stderr).strip())\n"
                "    try:\n"
                "        s.sendto(('a7-guest-'+item).encode(), (ip, int(port)))\n"
                "        print('SENT', item)\n"
                "    except OSError as exc:\n"
                "        print('SEND_FAIL', item, exc.errno, exc)\n"
            )
            guest_exec(
                client,
                ident,
                ["python3", "-c", script, *dests],
                f"pr333-a7-probe-send-{STAMP}",
            )
        finally:
            op(
                client,
                "box_update",
                {"box_id": ident, "internet": False},
                f"pr333-a7-probe-inet-off-{STAMP}",
            )
            op(
                client,
                "box_wait_ready",
                {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a7-probe-ready-off-{STAMP}",
            )
        print("PR333_A7_GUEST_UDP_PROBE=DONE", flush=True)


if __name__ == "__main__":
    main()
