#!/usr/bin/env python3
"""Capture A7 nested-guest UDP probes on the packet-lab bridge and uplink.

Internet is enabled only for the send, then restored. Does not change
protected prefixes or reboot the lab.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a7.receipt"
NAME_A = "pr333-a7-a"
STAMP = "20261221e"
PCAP = "/root/pr333/a7-guest-udp.pcap"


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


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 3 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit(
            "usage: pr333_a7_guest_udp_capture.py --exact-installed-lab IP:PORT [IP:PORT ...]"
        )
    dests = sys.argv[2:]
    token_from_receipt(RECEIPT)
    if os.path.exists(PCAP):
        os.remove(PCAP)
    tcpdump = subprocess.Popen(
        ["tcpdump", "-ni", "any", "-U", "-w", PCAP, "udp", "and", "portrange", "19241-19244"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.5)
    if tcpdump.poll() is not None:
        raise SystemExit("tcpdump failed to start: " + (tcpdump.stderr.read() if tcpdump.stderr else ""))
    print("CAPTURE_STARTED", tcpdump.pid, flush=True)
    try:
        with LoopbackMCP(token=token_from_receipt(RECEIPT), allow_mutations=True, timeout=60) as client:
            boxes = listed_boxes(client)
            if NAME_A not in boxes:
                raise SystemExit("pr333-a7-a missing")
            ident = box_id(boxes[NAME_A])
            print("A7_A", ident, flush=True)
            op(client, "box_update", {"box_id": ident, "internet": True}, f"pr333-a7-cap-inet-on-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a7-cap-ready-on-{STAMP}",
            )
            try:
                script = (
                    "import socket,sys\n"
                    "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
                    "for item in sys.argv[1:]:\n"
                    "    ip,port=item.rsplit(':',1)\n"
                    "    s.sendto(('a7-guest-cap-'+item).encode(), (ip, int(port)))\n"
                    "    print('SENT', item)\n"
                )
                done = op(
                    client,
                    "box_exec",
                    {
                        "box_id": ident,
                        "argv": ["python3", "-c", script, *dests],
                        "timeout_ms": 15000,
                    },
                    f"pr333-a7-cap-send-{STAMP}",
                )
                output = client.call(
                    "operation_output_get",
                    {"operation_id": done["operation_id"], "stream": "both"},
                ).structured
                for stream in output.get("streams") or []:
                    text = stream.get("content_text")
                    if text is None and stream.get("content_base64"):
                        import base64

                        text = base64.b64decode(stream["content_base64"]).decode("utf-8", "replace")
                    if text:
                        print(stream.get("stream"), text, end="" if text.endswith("\n") else "\n", flush=True)
            finally:
                op(
                    client,
                    "box_update",
                    {"box_id": ident, "internet": False},
                    f"pr333-a7-cap-inet-off-{STAMP}",
                )
                op(
                    client,
                    "box_wait_ready",
                    {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                    f"pr333-a7-cap-ready-off-{STAMP}",
                )
    finally:
        time.sleep(0.5)
        tcpdump.terminate()
        try:
            tcpdump.wait(timeout=5)
        except subprocess.TimeoutExpired:
            tcpdump.kill()
            tcpdump.wait(timeout=5)
    subprocess.check_call(["tcpdump", "-nn", "-r", PCAP])
    print("PR333_A7_GUEST_UDP_CAPTURE=DONE", flush=True)


if __name__ == "__main__":
    main()
