#!/usr/bin/env python3
"""Installed A3 ordinary-LAN HTTPS on/off/on for the bb2f0294 lab.

Uses the live ordinary-LAN pin from this lab's certificate. Requires
independent L1 allow during guest denial, protected denial on/off, and
packet capture. Does not treat a protected outer address as the ordinary
LAN fixture and does not claim WAN or IPv6 coverage.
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
HELPER = Path("/root/pr333/lan_installed_https.py")
HELPER_SHA = "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
LAN_IP = "192.168.254.2"
PROTECTED_IP = ""
IMAGE = "boxweave-ubuntu-24.04"
NAME = "pr333-bb2f-a3g"
STAMP = "20261221bb2fa3h"
PIN = ""
EXPECT_SHA = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_COMMIT = "bb2f0294562df7d4973d6b8dfe0f398ff144c61a"


def pin_build() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    print("INSTALLED", info.strip(), "SHA", sha, flush=True)
    if sha != EXPECT_SHA or EXPECT_COMMIT not in info:
        raise SystemExit("installed binary is not the pinned bb2f0294 candidate")


def live_pin() -> str:
    live = subprocess.check_output(
        ["openssl", "x509", "-in", "/root/pr333/a3-ordinary-lan/simwan6.crt", "-outform", "DER"],
    )
    return hashlib.sha256(live).hexdigest()


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a3", agent_ref="pr333-owner")).structured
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


def guest_https(client: LoopbackMCP, box_id: str, mode: str, ip: str, key: str) -> tuple[int, str, str]:
    done = op(
        client,
        "box_exec",
        {
            "box_id": box_id,
            "argv": ["python3", "/root/lan_installed_https.py", mode, ip, "--pin", PIN],
            "timeout_ms": 20000,
        },
        key,
    )
    import base64

    out = client.operation_output(done["operation_id"])
    err = client.operation_output(done["operation_id"], stream="stderr")
    text = ""
    for chunk in (out, err):
        if chunk.get("text"):
            text += chunk["text"]
        elif chunk.get("content_base64"):
            text += base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
        elif chunk.get("stdout") or chunk.get("stderr"):
            text += (chunk.get("stdout") or "") + (chunk.get("stderr") or "")
    print(f"GUEST {mode} {ip} {done['operation_id']} exit={out.get('exit_code')}\n{text}", flush=True)
    return int(out.get("exit_code", -1)), text, done["operation_id"]


def host_allow(ip: str) -> bool:
    proc = subprocess.run(
        ["python3", str(HELPER), "allow", ip, "--pin", PIN],
        capture_output=True,
        text=True,
    )
    print(f"L1_ALLOW {ip} rc={proc.returncode}\n{proc.stdout}{proc.stderr}", flush=True)
    return proc.returncode == 0 and "PINNED_HTTPS_OK" in proc.stdout


def start_capture() -> subprocess.Popen:
    proc = subprocess.Popen(
        ["tcpdump", "-i", "s25s6host", "-nn", "-U", "-w", "/root/pr333/a3-s25s6host.pcap"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    time.sleep(1)
    if proc.poll() is not None:
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        raise SystemExit(f"tcpdump failed: {err}")
    print("CAPTURE_STARTED s25s6host", flush=True)
    return proc


def stop_capture(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    dump = subprocess.run(
        ["tcpdump", "-nn", "-r", "/root/pr333/a3-s25s6host.pcap"],
        capture_output=True,
        text=True,
    )
    print("CAPTURE_DUMP", dump.returncode, flush=True)
    print(dump.stdout[-4000:] if dump.stdout else dump.stderr, flush=True)


def start_protected() -> None:
    work = Path("/root/pr333/a3-protected")
    work.mkdir(mode=0o700, exist_ok=True)
    cert, key = work / "prot.crt", work / "prot.key"
    if not cert.exists():
        subprocess.check_call(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                "-subj", "/CN=protected-lab", "-keyout", str(key), "-out", str(cert),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    log = open("/root/pr333/a3-protected.log", "ab", buffering=0)
    subprocess.Popen(
        ["python3", str(HELPER), "serve", PROTECTED_IP, "--cert", str(cert), "--key", str(key)],
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )
    time.sleep(1)
    proc = subprocess.run(
        ["python3", "-c", f"import socket; s=socket.create_connection(('{PROTECTED_IP}',8443),3); s.close(); print('PROTECTED_HOST_TCP_OK')"],
        capture_output=True,
        text=True,
    )
    print(proc.stdout + proc.stderr, flush=True)
    if proc.returncode != 0:
        raise SystemExit("protected host responder did not accept local TCP")


def main() -> None:
    global PIN
    global PROTECTED_IP
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_bb2f_a3_ordinary_https.py --exact-installed-lab")
    pin_build()
    if hashlib.sha256(HELPER.read_bytes()).hexdigest() != HELPER_SHA:
        raise SystemExit("HTTPS helper digest mismatch")
    digest = live_pin()
    print("LIVE_PIN", digest, flush=True)
    if len(digest) != 64:
        raise SystemExit("live ordinary LAN pin missing")
    PIN = digest
    record = Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text()
    print("LAN_RECORD_HAS_S25S6HOST", "s25s6host" in record, flush=True)
    if "s25s6host" not in record:
        raise SystemExit("installed uplink is not the ordinary-LAN fixture")
    addr = subprocess.check_output(["ip", "-4", "-o", "addr", "show", "dev", "eth0"], text=True)
    PROTECTED_IP = addr.split()[3].split("/")[0]
    print("PROTECTED_IP", PROTECTED_IP, flush=True)
    if not PROTECTED_IP.startswith("10.249.1."):
        raise SystemExit("protected outer address is not on 10.249.1.0/24")
    start_protected()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        if NAME not in boxes:
            op(
                client,
                "box_create",
                {
                    "name": NAME,
                    "cpu": 1,
                    "memory_mib": 512,
                    "disk_gib": 4,
                    "image": IMAGE,
                    "internet": True,
                    "start": True,
                    "boot.autostart": False,
                },
                f"pr333-a3-create-guest-{STAMP}",
            )
            boxes = listed(client)
        box_id = boxes[NAME]["box_id"]
        print("GUEST_ID", box_id, flush=True)
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a3-ready-guest-{STAMP}",
        )
        op(
            client,
            "box_file_apply",
            {
                "box_id": box_id,
                "mode": "create",
                "path": "/root/lan_installed_https.py",
                "permissions": 493,
                "content_text": HELPER.read_text(),
            },
            f"pr333-a3-deliver-guest-https-{STAMP}",
        )
        if not host_allow(LAN_IP):
            raise SystemExit("L1 ordinary LAN control failed before guest samples")
        capture = start_capture()
        try:
            rc, text, _ = guest_https(client, box_id, "allow", LAN_IP, f"pr333-a3-guest-allow-on-{STAMP}")
            if rc != 0 or "PINNED_HTTPS_OK" not in text:
                raise SystemExit("guest ordinary LAN allow with Internet on failed")
            op(client, "box_update", {"box_id": box_id, "internet": False}, f"pr333-a3-guest-internet-off-{STAMP}")
            rc, text, _ = guest_https(client, box_id, "deny", LAN_IP, f"pr333-a3-guest-deny-off-{STAMP}")
            if not host_allow(LAN_IP):
                raise SystemExit("L1 ordinary LAN control failed during guest denial")
            if rc != 0 or "TCP_UNREACHABLE" not in text:
                raise SystemExit("guest ordinary LAN deny with Internet off failed")
            rc, text, _ = guest_https(client, box_id, "deny", PROTECTED_IP, f"pr333-a3-guest-protected-off-{STAMP}")
            if rc != 0 or "TCP_UNREACHABLE" not in text:
                raise SystemExit("guest protected deny with Internet off failed")
            op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-guest-internet-on-{STAMP}")
            rc, text, _ = guest_https(client, box_id, "allow", LAN_IP, f"pr333-a3-guest-allow-reon-{STAMP}")
            if rc != 0 or "PINNED_HTTPS_OK" not in text:
                raise SystemExit("guest ordinary LAN allow after Internet on failed")
            rc, text, _ = guest_https(client, box_id, "deny", PROTECTED_IP, f"pr333-a3-guest-protected-on-{STAMP}")
            if rc != 0 or "TCP_UNREACHABLE" not in text:
                raise SystemExit("guest protected deny with Internet on failed")
        finally:
            stop_capture(capture)
        print("PR333_A3_ORDINARY_LAN=PASS", flush=True)


if __name__ == "__main__":
    main()
