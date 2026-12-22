#!/usr/bin/env python3
"""PR #333 A5 live TCP/UDP revoke using Incus-observed hold status.

Retest of live revoke, granted internet toggle, concurrent restart/update,
and delete refusal while a confirmed grant is active. New idempotency keys.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    NAME_A,
    NAME_B,
    RECEIPT,
    guest,
    instance_ipv4,
    listed_boxes,
    op,
)

PROJECT = "user-1001"
TCP_SERVER = r"""
import socket, threading
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18131)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        def hold(conn):
            try:
                conn.sendall(b"A5LIVE")
                while True:
                    data=conn.recv(16)
                    if not data: break
                    conn.sendall(data)
            except OSError:
                pass
            finally:
                conn.close()
        threading.Thread(target=hold, args=(c,), daemon=True).start()
serve()
"""
UDP_SERVER = r"""
import socket
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18132))
while True:
    data, addr = s.recvfrom(64)
    s.sendto(b"A5UDP:"+data, addr)
"""
START_TCP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(TCP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
START_UDP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(UDP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HOLD_BG = r"""
import socket,sys,time,os
pid=os.fork()
if pid>0:
    print("HOLD_PID", pid)
    sys.exit(0)
os.setsid()
open("/tmp/pr333-a5-hold.status","w").write("STARTING\n")
try:
    s=socket.create_connection((sys.argv[1],18131), timeout=3)
except OSError:
    open("/tmp/pr333-a5-hold.status","w").write("CONNECT_FAIL\n")
    sys.exit(7)
got=s.recv(16)
if got!=b"A5LIVE":
    open("/tmp/pr333-a5-hold.status","w").write("BANNER_FAIL\n")
    sys.exit(8)
open("/tmp/pr333-a5-hold.status","w").write("OPEN\n")
deadline=time.time()+float(sys.argv[2])
while time.time()<deadline:
    try:
        s.sendall(b"P")
        s.settimeout(1)
        echo=s.recv(16)
        if echo!=b"P":
            open("/tmp/pr333-a5-hold.status","w").write("ECHO_FAIL\n")
            sys.exit(9)
    except OSError:
        open("/tmp/pr333-a5-hold.status","w").write("DROPPED\n")
        sys.exit(7)
    time.sleep(0.2)
open("/tmp/pr333-a5-hold.status","w").write("STILL_OPEN\n")
"""
FRESH_TCP = r"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1],18131), timeout=3)
except OSError:
    sys.exit(7)
got=s.recv(16)
sys.exit(0 if got==b"A5LIVE" else 8)
"""
UDP_PROBE = r"""
import socket,sys
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(2)
try:
    s.sendto(b"PING", (sys.argv[1], 18132))
    data,_=s.recvfrom(64)
    if data!=b"A5UDP:PING":
        sys.exit(8)
except OSError:
    sys.exit(7)
"""
WAN = r"""
import http.client,ssl,sys
try:
    c=http.client.HTTPSConnection("example.com", timeout=8, context=ssl.create_default_context())
    c.request("GET","/")
    r=c.getresponse(); r.read()
    if r.status>=500: sys.exit(8)
except OSError:
    sys.exit(7)
"""


def admit(client: LoopbackMCP, name: str, args: dict, key: str) -> str:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a5")).structured
    return reply["operation_id"]


def finish(client: LoopbackMCP, operation_id: str, name: str) -> dict:
    done = client.poll_operation(operation_id, seconds=180)
    print(name, operation_id, done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {operation_id} state={done['state']}")
    return done


def hold_status() -> str:
    proc = subprocess.run(
        ["incus", "exec", NAME_A, "--project", PROJECT, "--", "cat", "/tmp/pr333-a5-hold.status"],
        text=True,
        capture_output=True,
    )
    text = (proc.stdout or "").strip()
    print("HOLD_STATUS", text, "rc", proc.returncode, flush=True)
    return text


def source_allows_peer() -> bool:
    raw = subprocess.check_output(
        ["incus", "config", "show", NAME_A, "--project", PROJECT, "--expanded"],
        text=True,
    )
    acl = ""
    for line in raw.splitlines():
        if line.strip().startswith("security.acls:"):
            acl = line.split(":", 1)[1].strip()
            break
    if not acl:
        raise SystemExit("source ACL missing")
    shown = subprocess.check_output(["incus", "network", "acl", "show", acl], text=True)
    print(shown, flush=True)
    return "exact peer" in shown and "action: allow" in shown


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a5_live_revoke_r5.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        for suffix, box, name in (("a", a, NAME_A), ("b", b, NAME_B)):
            if boxes[name].get("native_state") != "Running":
                op(client, "box_start", {"box_id": box}, f"pr333-a5r5-start-{suffix}-20261220")
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a5r5-ready-{suffix}-20261220",
            )
        if source_allows_peer():
            op(
                client,
                "box_peer_set",
                {"source_box_id": a, "target_box_id": b, "allow": False},
                "pr333-a5r5-pre-cleanup-revoke-20261220",
            )
        guest(client, b, START_TCP, "pr333-a5r5-tcp-server-20261220")
        guest(client, b, START_UDP, "pr333-a5r5-udp-server-20261220")
        time.sleep(1)
        ip_b = instance_ipv4(NAME_B)
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, "pr333-a5r5-grant-20261220")
        guest(client, a, UDP_PROBE, "pr333-a5r5-udp-allow-20261220", ip_b)
        guest(client, a, FRESH_TCP, "pr333-a5r5-tcp-allow-20261220", ip_b)
        guest(client, a, HOLD_BG, "pr333-a5r5-hold-bg-20261220", ip_b, "20")
        time.sleep(2)
        status = hold_status()
        if status != "OPEN":
            raise SystemExit(f"held TCP was not open before revoke: {status!r}")
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, "pr333-a5r5-revoke-20261220")
        time.sleep(2)
        status = hold_status()
        if status in ("OPEN", "STILL_OPEN"):
            raise SystemExit(f"held TCP survived confirmed revoke: {status!r}")
        guest(client, a, UDP_PROBE, "pr333-a5r5-udp-deny-20261220", ip_b, expected=7)
        guest(client, a, FRESH_TCP, "pr333-a5r5-tcp-fresh-deny-20261220", ip_b, expected=7)

        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, "pr333-a5r5-regrant-20261220")
        op(client, "box_update", {"box_id": a, "internet": False}, "pr333-a5r5-inet-off-20261220")
        guest(client, a, WAN, "pr333-a5r5-wan-off-20261220", expected=7)
        guest(client, a, UDP_PROBE, "pr333-a5r5-udp-grant-inet-off-20261220", ip_b)
        op(client, "box_update", {"box_id": a, "internet": True}, "pr333-a5r5-inet-on-20261220")
        guest(client, a, WAN, "pr333-a5r5-wan-on-20261220")

        start_id = admit(client, "box_start", {"box_id": b, "mode": "restart"}, "pr333-a5r5-restart-b-20261220")
        upd_id = admit(client, "box_update", {"box_id": a, "description": "pr333-a5-concurrent"}, "pr333-a5r5-update-a-20261220")
        finish(client, start_id, "restart-b")
        finish(client, upd_id, "update-a")
        op(
            client,
            "box_wait_ready",
            {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            "pr333-a5r5-ready-b-after-restart-20261220",
        )
        guest(client, b, START_TCP, "pr333-a5r5-tcp-server-after-20261220")
        guest(client, b, START_UDP, "pr333-a5r5-udp-server-after-20261220")
        time.sleep(1)
        ip_b = instance_ipv4(NAME_B)
        guest(client, a, UDP_PROBE, "pr333-a5r5-udp-after-concurrent-20261220", ip_b)
        refused = False
        try:
            admit(client, "box_delete", {"box_id": b}, "pr333-a5r5-delete-while-granted-20261220")
        except MCPToolError as exc:
            print("A5_DELETE_WHILE_GRANTED", exc.diagnostic, flush=True)
            refused = True
        if not refused:
            raise SystemExit("delete was admitted while a confirmed grant was active")
        boxes = listed_boxes(client)
        if NAME_B not in boxes or boxes[NAME_B]["box_id"] != b:
            raise SystemExit("box B disappeared after refused delete")
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, "pr333-a5r5-final-revoke-20261220")
        guest(client, a, UDP_PROBE, "pr333-a5r5-udp-final-deny-20261220", ip_b, expected=7)
        print("PR333_A5_LIVE_REVOKE=PASS", flush=True)


if __name__ == "__main__":
    main()
