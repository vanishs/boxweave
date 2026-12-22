#!/usr/bin/env python3
"""A3 established ordinary-LAN flow across an Internet toggle.

Starts a pinned LAN HTTPS request, turns Internet off while the guest still
holds the connection, then records whether the established flow completed.
Fresh connections remain a separate sample. Does not claim WAN coverage.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a3.receipt"
NAME = "pr333-a3-guestb"
LAN_IP = "192.168.254.2"
STAMP = "20261221y"
HELPER = Path("/root/pr333/lan_installed_https.py")


def live_pin() -> str:
    der = subprocess.check_output(
        ["openssl", "x509", "-in", "/root/pr333/a3-ordinary-lan/simwan6.crt", "-outform", "DER"],
    )
    return hashlib.sha256(der).hexdigest()


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a3", agent_ref="pr333-owner")
    ).structured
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


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str, timeout_ms: int = 30000) -> tuple[int, str, str]:
    done = op(client, "box_exec", {"box_id": box_id, "argv": argv, "timeout_ms": timeout_ms}, key)
    code, text = output_text(client, done["operation_id"])
    print("GUEST", done["operation_id"], "exit", code, flush=True)
    print(text, end="" if text.endswith("\n") else "\n", flush=True)
    return code, text, done["operation_id"]


HOLD = r"""
import hashlib,socket,ssl,sys,time,os
pin=sys.argv[1]
pid=os.fork()
if pid>0:
    print("HOLD_PID", pid, flush=True)
    sys.exit(0)
os.setsid()
open("/tmp/pr333-a3-est.status","w").write("STARTING\n")
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
ctx.check_hostname=False
ctx.verify_mode=ssl.CERT_NONE
try:
    raw=socket.create_connection(("192.168.254.2",8443), timeout=4)
    tls=ctx.wrap_socket(raw)
except OSError as exc:
    open("/tmp/pr333-a3-est.status","w").write("CONNECT_FAIL %s\n"%type(exc).__name__)
    sys.exit(7)
digest=hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
if digest!=pin:
    open("/tmp/pr333-a3-est.status","w").write("PIN_MISMATCH\n")
    sys.exit(8)
open("/tmp/pr333-a3-est.status","w").write("OPEN\n")
time.sleep(8)
try:
    tls.sendall(b"GET /probe HTTP/1.0\r\nHost: lan-lab\r\n\r\n")
    data=tls.recv(64)
except OSError as exc:
    open("/tmp/pr333-a3-est.status","w").write("DROPPED %s\n"%type(exc).__name__)
    sys.exit(7)
open("/tmp/pr333-a3-est.status","w").write("DONE %r\n"%data[:20])
"""


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a3_established.py --exact-installed-lab")
    pin = live_pin()
    print("LAN_PIN", pin, flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        box_id = boxes[NAME]["box_id"]
        print("GUEST_ID", box_id, "INTERNET", boxes[NAME].get("internet"), flush=True)
        if boxes[NAME].get("internet") is not True:
            op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-est-on-{STAMP}")
        guest(client, box_id, ["python3", "-c", HOLD, pin], f"pr333-a3-est-hold-{STAMP}")
        for _ in range(20):
            code, text, _ = guest(
                client,
                box_id,
                ["bash", "-lc", "cat /tmp/pr333-a3-est.status"],
                f"pr333-a3-est-poll-{STAMP}-{int(time.time()*1000)}",
            )
            if "OPEN" in text:
                break
            time.sleep(0.3)
        else:
            raise SystemExit("established LAN flow never opened")
        op(client, "box_update", {"box_id": box_id, "internet": False}, f"pr333-a3-est-off-{STAMP}")
        l1 = subprocess.run(["python3", str(HELPER), "allow", LAN_IP, "--pin", pin], capture_output=True, text=True)
        print("L1_LAN_DURING_OFF", l1.returncode, l1.stdout, l1.stderr, flush=True)
        guest(
            client,
            box_id,
            ["python3", "/root/lan_installed_https.py", "deny", LAN_IP, "--pin", pin],
            f"pr333-a3-est-fresh-deny-{STAMP}",
        )
        time.sleep(8)
        guest(client, box_id, ["bash", "-lc", "echo STATUS; cat /tmp/pr333-a3-est.status; echo DNS; getent hosts example.com || true; echo GW; ping -c1 -W2 10.107.145.1 || echo GW_FAIL"], f"pr333-a3-est-observe-{STAMP}")
        op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-est-reon-{STAMP}")
        guest(
            client,
            box_id,
            ["python3", "/root/lan_installed_https.py", "allow", LAN_IP, "--pin", pin],
            f"pr333-a3-est-reon-allow-{STAMP}",
        )
    print("PR333_A3_ESTABLISHED=DONE", flush=True)


if __name__ == "__main__":
    main()
