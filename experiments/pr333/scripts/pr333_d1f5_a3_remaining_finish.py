#!/usr/bin/env python3
"""Finish remaining A3 rows after remaining-r2 leftover Forward.

Deletes only the observed leftover Forward 329166ad427a91beec57cb56a4c24a2c
on guest pr333-d1f5-a3g, re-proves loopback Forward delivery, then runs
stopped-Box internet disable and restore. Pins the installed d1f5cb76
binary. Does not claim IPv6 or public WAN coverage. Does not edit
conntrack or nftables. Does not replay remaining-r2 keys.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a3.receipt"
GUEST = "pr333-d1f5-a3g"
LAN_IP = "192.168.254.2"
FWD_GUEST_PORT = 18142
FWD_HOST_PORT = 18143
STAMP = "20261222d1f5r3"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
PIN_FILE = Path("/root/pr333/candidate.sha")
HELPER = Path("/root/pr333/lan_installed_https.py")
HELPER_SHA = "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
LEFTOVER_FORWARD = "329166ad427a91beec57cb56a4c24a2c"
LOG_DIR = Path("/root/pr333/a3-remaining-d1f5-r3")


def expected_sha() -> str:
    text = PIN_FILE.read_text().strip()
    if len(text) != 64:
        raise SystemExit("candidate SHA pin missing")
    return text


def pin_build() -> None:
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True).strip()
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    print("INSTALLED", info, "SHA", sha, flush=True)
    if sha != expected_sha() or EXPECT_COMMIT not in info:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")
    if hashlib.sha256(HELPER.read_bytes()).hexdigest() != HELPER_SHA:
        raise SystemExit("HTTPS helper digest mismatch")


def live_pin() -> str:
    der = subprocess.check_output(
        ["openssl", "x509", "-in", "/root/pr333/a3-ordinary-lan/simwan6.crt", "-outform", "DER"],
    )
    return hashlib.sha256(der).hexdigest()


def op(client: LoopbackMCP, name: str, args: dict, key: str, seconds: float = 180) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a3", agent_ref="pr333-owner")
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=seconds)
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


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str, timeout_ms: int = 20000) -> tuple[int, str, str]:
    done = op(client, "box_exec", {"box_id": box_id, "argv": argv, "timeout_ms": timeout_ms}, key)
    code, text = output_text(client, done["operation_id"])
    print("GUEST", done["operation_id"], "exit", code, flush=True)
    print(text, end="" if text.endswith("\n") else "\n", flush=True)
    return code, text, done["operation_id"]


def https(client: LoopbackMCP, box_id: str, mode: str, pin: str, key: str) -> tuple[int, str]:
    code, text, _ = guest(
        client, box_id, ["python3", "/root/lan_installed_https.py", mode, LAN_IP, "--pin", pin], key
    )
    return code, text


def l1_allow(pin: str) -> bool:
    proc = subprocess.run(
        ["python3", str(HELPER), "allow", LAN_IP, "--pin", pin], capture_output=True, text=True
    )
    print("L1_ALLOW", proc.returncode, proc.stdout, proc.stderr, flush=True)
    return proc.returncode == 0 and "PINNED_HTTPS_OK" in proc.stdout


def forward_rows(listed_fwd: dict) -> list[dict]:
    rows = listed_fwd.get("forwards") or listed_fwd.get("items") or listed_fwd.get("endpoints") or []
    return [row for row in rows if isinstance(row, dict)]


def forward_listen_port(row: dict) -> int:
    endpoints = row.get("endpoints") or {}
    listen = endpoints.get("listen") or {}
    for value in (row.get("listen_port"), listen.get("port"), row.get("host_port")):
        if value is None:
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return 0


def probe_forward() -> tuple[int, str, str]:
    proc = subprocess.run(
        [
            "python3",
            "-c",
            f"import socket; s=socket.create_connection(('127.0.0.1',{FWD_HOST_PORT}),2); print(s.recv(16).decode()); s.close()",
        ],
        capture_output=True,
        text=True,
    )
    print("FORWARD_L1", proc.returncode, proc.stdout, proc.stderr, flush=True)
    return proc.returncode, proc.stdout, proc.stderr


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a3_remaining_finish.py --exact-installed-lab")
    pin_build()
    pin = live_pin()
    print("LAN_PIN", pin, flush=True)
    LOG_DIR.mkdir(mode=0o700, exist_ok=True)
    token = token_from_receipt(RECEIPT)
    results = {}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        if GUEST not in boxes:
            raise SystemExit("stream guest missing")
        guest_id = boxes[GUEST]["box_id"]
        print("GUEST_ID", guest_id, flush=True)
        listed_fwd = client.call("endpoint_forward_list", {"box_id": guest_id}).structured
        print("FORWARD_LIST_BEFORE", json.dumps(listed_fwd, sort_keys=True), flush=True)
        leftover = None
        for row in forward_rows(listed_fwd):
            fid = row.get("forward_id") or row.get("id")
            if fid == LEFTOVER_FORWARD or forward_listen_port(row) == FWD_HOST_PORT:
                leftover = fid
        if leftover:
            print("LEFTOVER_FORWARD", leftover, flush=True)
            if leftover != LEFTOVER_FORWARD:
                raise SystemExit("unexpected leftover Forward identity")
            leftover_probe = probe_forward()
            results["leftover_forward_live"] = leftover_probe[0] == 0 and "FWDOK" in leftover_probe[1]
            op(client, "endpoint_forward_delete", {"forward_id": leftover}, f"pr333-a3-fwd-del-leftover-{STAMP}")
        else:
            print("LEFTOVER_FORWARD none", flush=True)
            results["leftover_forward_live"] = False

        after_delete = client.call("endpoint_forward_list", {"box_id": guest_id}).structured
        print("FORWARD_LIST_AFTER_DELETE", json.dumps(after_delete, sort_keys=True), flush=True)
        if any((row.get("forward_id") or row.get("id")) == LEFTOVER_FORWARD for row in forward_rows(after_delete)):
            raise SystemExit("leftover Forward still listed after delete")

        if boxes[GUEST].get("internet") is not True:
            op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-fin-on0-{STAMP}")
        native = (listed(client).get(GUEST) or {}).get("native_state") or (listed(client).get(GUEST) or {}).get("status")
        print("GUEST_NATIVE", native, flush=True)
        if str(native).lower() == "stopped":
            op(client, "box_start", {"box_id": guest_id}, f"pr333-a3-fin-start0-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": guest_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a3-fin-ready0-{STAMP}",
            )

        fwd_listen = (
            "import socket,threading,time\n"
            "s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            f"s.bind(('0.0.0.0', {FWD_GUEST_PORT})); s.listen(8)\n"
            "def serve():\n"
            "    while True:\n"
            "        c,_=s.accept(); c.sendall(b'FWDOK'); c.close()\n"
            "threading.Thread(target=serve, daemon=True).start()\n"
            "print('FWD_LISTEN', flush=True)\n"
            "time.sleep(40)\n"
        )
        start_fwd = (
            "import subprocess; p=subprocess.Popen(['python3','-c',"
            + json.dumps(fwd_listen)
            + "], stdout=open('/tmp/pr333-a3-fwd-listen-r3.log','w'), stderr=subprocess.STDOUT, start_new_session=True); print('FWD_PID', p.pid)"
        )
        guest(client, guest_id, ["python3", "-c", start_fwd], f"pr333-a3-fwd-listen-{STAMP}")
        time.sleep(0.5)
        created = op(
            client,
            "endpoint_forward_create",
            {
                "box_id": guest_id,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": FWD_HOST_PORT},
                    "connect": {"type": "tcp", "port": FWD_GUEST_PORT},
                },
            },
            f"pr333-a3-fwd-create-{STAMP}",
        )
        listed_fwd = client.call("endpoint_forward_list", {"box_id": guest_id}).structured
        print("FORWARD_LIST", json.dumps(listed_fwd, sort_keys=True), flush=True)
        fwd_id = None
        for row in forward_rows(listed_fwd):
            if forward_listen_port(row) == FWD_HOST_PORT:
                fwd_id = row.get("forward_id") or row.get("id")
        print("FORWARD_ID", fwd_id, "CREATE", created["operation_id"], flush=True)
        if not fwd_id:
            raise SystemExit("forward id missing after create")
        probe = probe_forward()
        results["forward"] = probe[0] == 0 and "FWDOK" in probe[1]
        op(client, "endpoint_forward_delete", {"forward_id": fwd_id}, f"pr333-a3-fwd-del-{STAMP}")
        gone = client.call("endpoint_forward_list", {"box_id": guest_id}).structured
        print("FORWARD_LIST_AFTER", json.dumps(gone, sort_keys=True), flush=True)
        results["forward_deleted"] = not any(
            (row.get("forward_id") or row.get("id")) == fwd_id for row in forward_rows(gone)
        )

        op(client, "box_stop", {"box_id": guest_id}, f"pr333-a3-stop-{STAMP}")
        stopped = op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-stopped-off-{STAMP}")
        print("STOPPED_DISABLE", stopped["operation_id"], flush=True)
        info = client.call("box_get", {"box_id": guest_id}).structured
        print("STOPPED_GET", json.dumps(info.get("box") or info, sort_keys=True), flush=True)
        box = info.get("box") or info
        results["stopped_internet_false"] = box.get("internet") is False
        op(client, "box_start", {"box_id": guest_id}, f"pr333-a3-start-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": guest_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a3-start-ready-{STAMP}",
        )
        code, text = https(client, guest_id, "deny", pin, f"pr333-a3-stopped-deny-{STAMP}")
        results["stopped_deny"] = code == 0 and "TCP_UNREACHABLE" in text
        if not l1_allow(pin):
            raise SystemExit("L1 HTTPS control failed after stopped disable")
        results["stopped_l1_allow"] = True
        op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-stopped-on-{STAMP}")
        code, text = https(client, guest_id, "allow", pin, f"pr333-a3-stopped-allow-{STAMP}")
        results["stopped_allow"] = code == 0 and "PINNED_HTTPS_OK" in text
    (LOG_DIR / "results.json").write_text(json.dumps(results, sort_keys=True, indent=2) + "\n")
    print("RESULTS", json.dumps(results, sort_keys=True), flush=True)
    required = (
        "forward",
        "forward_deleted",
        "stopped_internet_false",
        "stopped_deny",
        "stopped_l1_allow",
        "stopped_allow",
    )
    if leftover and not results.get("leftover_forward_live"):
        print("LEFTOVER_FORWARD_PROBE_FAILED", flush=True)
    if not all(results.get(key) for key in required):
        raise SystemExit("PR333_A3_REMAINING_FINISH=FAIL")
    print("PR333_A3_REMAINING_FINISH=PASS", flush=True)


if __name__ == "__main__":
    main()
