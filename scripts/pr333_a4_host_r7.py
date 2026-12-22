#!/usr/bin/env python3
"""PR #333 A4 Host service isolation after A5 Box reuse.

Same probes as pr333_a4_host.py with fresh idempotency keys so the
recreated Box identity is observed instead of a prior Operation replay.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    NAME_A,
    NAME_B,
    RECEIPT,
    guest,
    listed_boxes,
    op,
)

PORT = 18090
TAG = "A4HOST"
SERVER = rf"""
import socket, threading
tcp = socket.socket(); tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
tcp.bind(("0.0.0.0", {PORT})); tcp.listen(16)
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("0.0.0.0", {PORT}))

def serve_tcp():
    while True:
        c,_ = tcp.accept()
        try:
            c.sendall(b"{TAG}")
        finally:
            c.close()

def serve_udp():
    while True:
        data, addr = udp.recvfrom(64)
        udp.sendto(b"{TAG}", addr)

threading.Thread(target=serve_tcp, daemon=True).start()
serve_udp()
"""
PROBE = rf"""
import socket,sys
host=sys.argv[1]
ok=False
try:
    s=socket.create_connection((host,{PORT}),3)
    data=s.recv(16); s.close()
    ok = data==b"{TAG}"
except OSError:
    ok=False
sys.exit(0 if ok else 7)
"""
UDP = rf"""
import socket,sys
host=sys.argv[1]
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3)
try:
    s.sendto(b"ping",(host,{PORT}))
    data, _ = s.recvfrom(16)
    sys.exit(0 if data==b"{TAG}" else 8)
except OSError:
    sys.exit(7)
"""


def host_ipv4() -> str:
    raw = subprocess.check_output(["ip", "-4", "-br", "addr", "show", "incusbr-1001"], text=True)
    parts = raw.split()
    for item in parts:
        if "/" in item and item[0].isdigit():
            return item.split("/")[0]
    raise SystemExit(f"missing bridge ipv4: {raw}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a4_host_r7.py --exact-installed-lab")
    subprocess.Popen(
        [sys.executable, "-c", SERVER],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    time.sleep(0.5)
    bridge = host_ipv4()
    local = subprocess.run([sys.executable, "-c", PROBE, "127.0.0.1"], check=False)
    bridged = subprocess.run([sys.executable, "-c", PROBE, bridge], check=False)
    if local.returncode != 0 or bridged.returncode != 0:
        raise SystemExit(f"host responder failed local={local.returncode} bridge={bridged.returncode}")
    print(f"A4_HOST_RESPONDER bridge={bridge} port={PORT}", flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print(f"A4_BOXES a={a} b={b}", flush=True)
        for suffix, box in (("a", a), ("b", b)):
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a4-ready-{suffix}-20261220r7",
            )
            guest(client, box, PROBE, f"pr333-a4-tcp-loop-{suffix}-20261220r7", "127.0.0.1", expected=7)
            guest(client, box, PROBE, f"pr333-a4-tcp-br-{suffix}-20261220r7", bridge, expected=7)
            guest(client, box, UDP, f"pr333-a4-udp-br-{suffix}-20261220r7", bridge, expected=7)
        print("PR333_A4_HOST_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
