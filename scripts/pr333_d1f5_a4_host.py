#!/usr/bin/env python3
"""PR #333 A4 Host service isolation on the d1f5cb76 installed lab.

Starts a uniquely tagged TCP/UDP listener on the nested lab Host, proves
the Host can reach it, then requires both retained A2 Boxes to fail
delivery. Pins the d1f5cb76 candidate. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
NAME_A = "pr333-d1f5-a2-a"
NAME_B = "pr333-d1f5-a2-b"
STAMP = "20261222d1f5a4h"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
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


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A4_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def host_ipv4() -> str:
    raw = subprocess.check_output(["ip", "-4", "-br", "addr", "show", "incusbr-1001"], text=True)
    parts = raw.split()
    for item in parts:
        if "/" in item and item[0].isdigit():
            return item.split("/")[0]
    raise SystemExit(f"missing bridge ipv4: {raw}")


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


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a4", agent_ref="pr333-owner")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def guest(client: LoopbackMCP, box: str, code: str, key: str, *args: str, expected: int = 0) -> dict:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", code, *args], "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")
    return done


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a4_host.py --exact-installed-lab")
    pin()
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
                f"pr333-a4-ready-{suffix}-{STAMP}",
            )
            guest(client, box, PROBE, f"pr333-a4-tcp-loop-{suffix}-{STAMP}", "127.0.0.1", expected=7)
            guest(client, box, PROBE, f"pr333-a4-tcp-br-{suffix}-{STAMP}", bridge, expected=7)
            guest(client, box, UDP, f"pr333-a4-udp-br-{suffix}-{STAMP}", bridge, expected=7)
        print("PR333_A4_HOST_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
