#!/usr/bin/env python3
"""A6 Peer retention across ordinary stop/start/restart on bb2f0294.

Starts the TCP listener in the guest background so Exec returns. Reuses
the leftover A5 pair. Regrants A->B if the earlier cleanup revoked it.
Requires confirmed grant, directional TCP after start/restart, reverse
deny, then ordinary stop. Does not add a foreign NIC.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a5.receipt"
NAME_A = "pr333-bb2f-a5a"
NAME_B = "pr333-bb2f-a5b"
PROJECT = "user-1001"
STAMP = "20261221bb2fa6pr2"
EXPECT_SHA = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_COMMIT = "bb2f0294562df7d4973d6b8dfe0f398ff144c61a"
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
    print("A6_PIN", json.dumps({"sha256": sha, "commit": info.get("commit")}), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned bb2f0294 candidate")


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a6")).structured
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
        for row in page.get("boxes") or []:
            boxes[row.get("name")] = row
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    data = ((got.get("sections") or {}).get("peers") or {}).get("data") or []
    print("PEERS", json.dumps(data, sort_keys=True, default=str), flush=True)
    return data


def ipv4(name: str) -> str:
    native = subprocess.check_output(["incus", "--project", PROJECT, "list", name, "-c", "4", "-f", "csv"], text=True)
    return native.split()[0]


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str, timeout_ms: int = 20000) -> tuple[int, str]:
    import base64

    done = op(client, "box_exec", {"box_id": box_id, "argv": argv, "timeout_ms": timeout_ms}, key)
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


def listen(client: LoopbackMCP, box_id: str, key: str) -> None:
    start = (
        "import subprocess,sys\n"
        f"p=subprocess.Popen([sys.executable,'-c',{START_TCP!r}],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)\n"
        "print('LISTEN_PID', p.pid)\n"
    )
    code, text = guest(client, box_id, ["python3", "-c", start], key)
    if code != 0 or "LISTEN_PID" not in text:
        raise SystemExit("listener did not start")
    time.sleep(0.5)
    ready, ready_text = guest(client, box_id, ["bash", "-lc", "test -f /tmp/pr333-a6-peer.ready && echo READY"], key + "-ready")
    if ready != 0 or "READY" not in ready_text:
        raise SystemExit("listener not ready")


def ensure_running(client: LoopbackMCP, name: str, box_id: str, tag: str) -> None:
    native = subprocess.check_output(["incus", "--project", PROJECT, "info", name], text=True)
    if not any(line.startswith("Status:") and "RUNNING" in line.upper() for line in native.splitlines()):
        op(client, "box_start", {"box_id": box_id}, f"pr333-a6-start-{tag}-{STAMP}")
    op(client, "box_wait_ready", {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a6-ready-{tag}-{STAMP}")


def confirmed(rows: list, target: str) -> bool:
    return any(row.get("target_box_id") == target and row.get("desired") and row.get("state") == "CONFIRMED" for row in rows)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_bb2f_a6_peer_retain_r2.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("PAIR", a, b, flush=True)
        ensure_running(client, NAME_A, a, "a")
        ensure_running(client, NAME_B, b, "b")
        rows = peers(client, a)
        if not confirmed(rows, b):
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, f"pr333-a6-grant-{STAMP}")
            rows = peers(client, a)
        if not confirmed(rows, b):
            raise SystemExit("A->B grant was not confirmed")
        listen(client, b, f"pr333-a6-listen-b-{STAMP}")
        ip_b = ipv4(NAME_B)
        ip_a = ipv4(NAME_A)
        print("IPS", ip_a, ip_b, flush=True)
        allow_code, allow_text = guest(client, a, ["python3", "-c", FRESH, ip_b], f"pr333-a6-allow0-{STAMP}")
        if allow_code != 0 or "TCP_OK" not in allow_text:
            raise SystemExit("baseline A->B TCP failed")
        deny_code, _ = guest(client, b, ["python3", "-c", FRESH, ip_a], f"pr333-a6-deny0-{STAMP}")
        if deny_code == 0:
            raise SystemExit("reverse B->A unexpectedly succeeded")
        op(client, "box_stop", {"box_id": a}, f"pr333-a6-stop-a-{STAMP}")
        op(client, "box_start", {"box_id": a}, f"pr333-a6-start-a-{STAMP}")
        op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a6-ready-a2-{STAMP}")
        rows = peers(client, a)
        if not confirmed(rows, b):
            raise SystemExit("grant not retained after stop/start")
        listen(client, b, f"pr333-a6-listen-b2-{STAMP}")
        allow_code, allow_text = guest(client, a, ["python3", "-c", FRESH, ipv4(NAME_B)], f"pr333-a6-allow1-{STAMP}")
        if allow_code != 0 or "TCP_OK" not in allow_text:
            raise SystemExit("A->B TCP failed after stop/start")
        deny_code, _ = guest(client, b, ["python3", "-c", FRESH, ipv4(NAME_A)], f"pr333-a6-deny1-{STAMP}")
        if deny_code == 0:
            raise SystemExit("reverse succeeded after stop/start")
        op(client, "box_start", {"box_id": a, "mode": "restart"}, f"pr333-a6-restart-a-{STAMP}")
        op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a6-ready-a3-{STAMP}")
        rows = peers(client, a)
        if not confirmed(rows, b):
            raise SystemExit("grant not retained after restart")
        listen(client, b, f"pr333-a6-listen-b3-{STAMP}")
        allow_code, allow_text = guest(client, a, ["python3", "-c", FRESH, ipv4(NAME_B)], f"pr333-a6-allow2-{STAMP}")
        if allow_code != 0 or "TCP_OK" not in allow_text:
            raise SystemExit("A->B TCP failed after restart")
        deny_code, _ = guest(client, b, ["python3", "-c", FRESH, ipv4(NAME_A)], f"pr333-a6-deny2-{STAMP}")
        if deny_code == 0:
            raise SystemExit("reverse succeeded after restart")
        op(client, "box_stop", {"box_id": a}, f"pr333-a6-stop-a2-{STAMP}")
        native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_A], text=True)
        if not any(line.startswith("Status:") and "STOPPED" in line.upper() for line in native.splitlines()):
            raise SystemExit("ordinary stop after retained grant failed")
        op(client, "box_start", {"box_id": a}, f"pr333-a6-start-a2-{STAMP}")
        print("PR333_BB2F_A6_PEER_RETAIN=PASS", flush=True)


if __name__ == "__main__":
    main()
