#!/usr/bin/env python3
"""PR #333 A6 Peer retention r2 across ordinary stop/start/restart on d1f5cb76.

Uses cleanup keys distinct from the in-test stop keys after the first helper
reused a completed stop original and then failed Delete of a still-running Box.

Creates a disposable A/B pair on the empty installed lab, grants A->B,
requires directional TCP with reverse deny, then repeats the packet checks
after stop/start and restart of A. Records UUID, MAC and IPv4 retention.
Ordinary stop remains available. Revokes the grant and deletes the pair.
Pins the d1f5cb76 candidate. Does not print tokens or change project policy.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
NAME_A = "pr333-d1f5-a6-peer-a"
NAME_B = "pr333-d1f5-a6-peer-b"
PROJECT = "user-1001"
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261222d1f5a6pr2"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
PORT = 18081
START_TCP = (
    "import os,socket,threading,time\n"
    "if os.path.exists('/tmp/pr333-a6-peer.pid'):\n"
    "    raise SystemExit(0)\n"
    "open('/tmp/pr333-a6-peer.pid','w').write(str(os.getpid()))\n"
    "s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
    f"s.bind(('0.0.0.0',{PORT})); s.listen(8)\n"
    "def loop():\n"
    "    while True:\n"
    "        c,_=s.accept(); c.sendall(b'PEER-OK'); c.close()\n"
    "threading.Thread(target=loop,daemon=True).start()\n"
    "open('/tmp/pr333-a6-peer.ready','w').write('1')\n"
    "time.sleep(600)\n"
)
FRESH = (
    "import socket,sys\n"
    "ip=sys.argv[1]\n"
    "s=socket.socket(); s.settimeout(3)\n"
    "try:\n"
    f"    s.connect((ip,{PORT})); data=s.recv(16); print('TCP_OK', data.decode()); raise SystemExit(0)\n"
    "except Exception as exc:\n"
    "    print('TCP_FAIL', type(exc).__name__); raise SystemExit(7)\n"
)


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A6_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a6", agent_ref="pr333-owner")).structured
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


def box_id(row: dict) -> str:
    return row.get("box_id") or row.get("box_uuid")


def peers(client: LoopbackMCP, target_id: str) -> list:
    got = client.call("box_get", {"box_id": target_id, "include": ["peers"]}).structured
    data = ((got.get("sections") or {}).get("peers") or {}).get("data") or []
    print("PEERS", json.dumps(data, sort_keys=True, default=str), flush=True)
    return data


def ipv4(name: str) -> str:
    native = subprocess.check_output(["incus", "--project", PROJECT, "list", name, "-c", "4", "-f", "csv"], text=True)
    return native.split()[0]


def native_id(name: str) -> dict[str, str]:
    uuid = subprocess.check_output(["incus", "--project", PROJECT, "config", "get", name, "volatile.uuid"], text=True).strip()
    mac = subprocess.check_output(["incus", "--project", PROJECT, "config", "device", "get", name, "eth0", "hwaddr"], text=True).strip()
    addr = subprocess.check_output(["incus", "--project", PROJECT, "config", "device", "get", name, "eth0", "ipv4.address"], text=True).strip()
    print("A6_IDENTITY", name, uuid, mac, addr, flush=True)
    return {"uuid": uuid, "mac": mac, "ipv4": addr}


def guest(client: LoopbackMCP, target_id: str, argv: list[str], key: str, timeout_ms: int = 20000) -> tuple[int, str]:
    done = op(client, "box_exec", {"box_id": target_id, "argv": argv, "timeout_ms": timeout_ms}, key)
    text = ""
    code = -1
    for stream in ("stdout", "stderr"):
        chunk = client.operation_output(done["operation_id"], stream=stream)
        if chunk.get("exit_code") is not None:
            code = int(chunk["exit_code"])
        piece = chunk.get("text") or ""
        if not piece and chunk.get("content_base64"):
            piece = base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
        text += piece
    print("GUEST", done["operation_id"], "exit", code, text.strip(), flush=True)
    return code, text


def listen(client: LoopbackMCP, target_id: str, key: str) -> None:
    start = (
        "import subprocess,sys\n"
        f"p=subprocess.Popen([sys.executable,'-c',{START_TCP!r}],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)\n"
        "print('LISTEN_PID', p.pid)\n"
    )
    code, text = guest(client, target_id, ["python3", "-c", start], key)
    if code != 0 or "LISTEN_PID" not in text:
        raise SystemExit("listener did not start")
    time.sleep(0.5)
    ready, ready_text = guest(client, target_id, ["bash", "-lc", "test -f /tmp/pr333-a6-peer.ready && echo READY"], key + "-ready")
    if ready != 0 or "READY" not in ready_text:
        raise SystemExit("listener not ready")


def confirmed(rows: list, target: str) -> bool:
    return any(row.get("target_box_id") == target and row.get("desired") and row.get("state") == "CONFIRMED" for row in rows)


def ensure_create(client: LoopbackMCP, name: str, stamp: str) -> str:
    boxes = listed(client)
    if name in boxes:
        raise SystemExit(f"{name} already exists; refuse recreate")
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
            "start": True,
        },
        f"pr333-a6pr-create-{stamp}",
    )
    boxes = listed(client)
    created_id = created.get("box_uuid") or created.get("box_id") or box_id(boxes[name])
    op(
        client,
        "box_wait_ready",
        {"box_id": created_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a6pr-ready-{stamp}",
    )
    return created_id


def packet_pair(client: LoopbackMCP, a: str, b: str, tag: str) -> None:
    listen(client, b, f"pr333-a6pr-listen-{tag}-{STAMP}")
    ip_a = ipv4(NAME_A)
    ip_b = ipv4(NAME_B)
    print("IPS", tag, ip_a, ip_b, flush=True)
    allow_code, allow_text = guest(client, a, ["python3", "-c", FRESH, ip_b], f"pr333-a6pr-allow-{tag}-{STAMP}")
    if allow_code != 0 or "TCP_OK" not in allow_text:
        raise SystemExit(f"A->B TCP failed at {tag}")
    deny_code, _ = guest(client, b, ["python3", "-c", FRESH, ip_a], f"pr333-a6pr-deny-{tag}-{STAMP}")
    if deny_code == 0:
        raise SystemExit(f"reverse B->A unexpectedly succeeded at {tag}")


def cleanup(client: LoopbackMCP, a: str | None, b: str | None) -> None:
    if a and b:
        rows = peers(client, a)
        if confirmed(rows, b):
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, f"pr333-a6pr-cleanup-revoke-{STAMP}")
        else:
            print("A6_GRANT_ALREADY_ABSENT", flush=True)
    for name, stamp in ((NAME_A, f"a-{STAMP}"), (NAME_B, f"b-{STAMP}")):
        boxes = listed(client)
        if name not in boxes:
            continue
        probe_id = box_id(boxes[name])
        status = (boxes[name].get("status") or boxes[name].get("native_state") or "").lower()
        if status == "running":
            op(client, "box_stop", {"box_id": probe_id}, f"pr333-a6pr-cleanup-stop-{stamp}")
        op(client, "box_delete", {"box_id": probe_id}, f"pr333-a6pr-cleanup-del-{stamp}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a6_peer_retain_r2.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    a = None
    b = None
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        try:
            a = ensure_create(client, NAME_A, f"a-{STAMP}")
            b = ensure_create(client, NAME_B, f"b-{STAMP}")
            print("PAIR", a, b, flush=True)
            before_a = native_id(NAME_A)
            before_b = native_id(NAME_B)
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, f"pr333-a6pr-grant-{STAMP}")
            rows = peers(client, a)
            if not confirmed(rows, b):
                raise SystemExit("A->B grant was not confirmed")
            packet_pair(client, a, b, "base")
            op(client, "box_stop", {"box_id": a}, f"pr333-a6pr-stop-a-{STAMP}")
            op(client, "box_start", {"box_id": a}, f"pr333-a6pr-start-a-{STAMP}")
            op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a6pr-ready-a2-{STAMP}")
            after_start = native_id(NAME_A)
            if after_start != before_a:
                raise SystemExit(f"A identity changed after stop/start: {before_a} -> {after_start}")
            rows = peers(client, a)
            if not confirmed(rows, b):
                raise SystemExit("grant not retained after stop/start")
            packet_pair(client, a, b, "start")
            op(client, "box_start", {"box_id": a, "mode": "restart"}, f"pr333-a6pr-restart-a-{STAMP}")
            op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a6pr-ready-a3-{STAMP}")
            after_restart = native_id(NAME_A)
            if after_restart != before_a:
                raise SystemExit(f"A identity changed after restart: {before_a} -> {after_restart}")
            if native_id(NAME_B) != before_b:
                raise SystemExit("B identity changed during A restart")
            rows = peers(client, a)
            if not confirmed(rows, b):
                raise SystemExit("grant not retained after restart")
            packet_pair(client, a, b, "restart")
            op(client, "box_stop", {"box_id": a}, f"pr333-a6pr-stop-a2-{STAMP}")
            native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_A], text=True)
            if not any(line.startswith("Status:") and "STOPPED" in line.upper() for line in native.splitlines()):
                raise SystemExit("ordinary stop after retained grant failed")
            op(client, "box_start", {"box_id": a}, f"pr333-a6pr-start-a2-{STAMP}")
            print("PR333_A6_PEER_RETAIN=PASS", flush=True)
        finally:
            cleanup(client, a, b)


if __name__ == "__main__":
    main()
