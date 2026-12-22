#!/usr/bin/env python3
"""Prove nested-guest tagged UDP delivery to the same-lab ordinary-LAN fixture.

The receiver is 192.168.254.2 inside s25simwan6 on this L1. That address is
outside the protected outer prefixes. This helper does not reboot the lab,
does not weaken protected ranges, and does not start A7 --control-source.
A same-lab fixture cannot survive L1 cold boot; success here is only a
positive UDP control.
"""
from __future__ import annotations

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
PORT = 19252
STAMP = "20261221s"
LOG = Path("/tmp/pr333-a3-udp-lan.log")
PCAP = Path("/root/pr333/a3-udp-lan.pcap")
TAG_L1 = b"a3-l1-udp-lan"
TAG_GUEST = b"a3-guest-udp-lan"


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


def guest_output(client: LoopbackMCP, operation_id: str) -> tuple[int, str]:
    output = client.call(
        "operation_output_get",
        {"operation_id": operation_id, "stream": "both"},
    ).structured
    stdout = ""
    stderr = ""
    for stream in output.get("streams") or []:
        text = stream.get("content_text")
        if text is None and stream.get("text"):
            text = stream.get("text")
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
    return int(output.get("exit_code", -1) if output.get("exit_code") is not None else -1), stdout + stderr


def start_listener() -> subprocess.Popen:
    if LOG.exists():
        LOG.unlink()
    script = (
        "import socket,time\n"
        f"s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
        f"s.bind(('{LAN_IP}', {PORT}))\n"
        "s.settimeout(1)\n"
        f"open('{LOG}','w').write('LISTEN\\n')\n"
        "end=time.time()+90\n"
        "while time.time()<end:\n"
        "    try:\n"
        "        data,addr=s.recvfrom(2048)\n"
        f"        open('{LOG}','a').write('RECV %s %s\\n'%(addr,data[:200]))\n"
        "    except TimeoutError:\n"
        "        pass\n"
        f"open('{LOG}','a').write('DONE\\n')\n"
    )
    proc = subprocess.Popen(
        ["ip", "netns", "exec", "s25simwan6", "python3", "-u", "-c", script],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    for _ in range(20):
        if LOG.exists() and "LISTEN" in LOG.read_text():
            print("LISTENER_READY", LOG.read_text().strip(), flush=True)
            return proc
        if proc.poll() is not None:
            err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
            raise SystemExit(f"listener exited early: {err}")
        time.sleep(0.2)
    raise SystemExit("listener did not become ready")


def start_capture() -> subprocess.Popen:
    if PCAP.exists():
        PCAP.unlink()
    proc = subprocess.Popen(
        ["tcpdump", "-i", "s25s6host", "-nn", "-U", "-w", str(PCAP), "udp", "port", str(PORT)],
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


def stop_proc(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def dump_capture() -> str:
    dump = subprocess.run(
        ["tcpdump", "-nn", "-r", str(PCAP)],
        capture_output=True,
        text=True,
    )
    text = dump.stdout or dump.stderr
    print("CAPTURE_DUMP", dump.returncode, flush=True)
    print(text[-4000:] if text else "", flush=True)
    return text


def l1_send() -> None:
    proc = subprocess.run(
        [
            "python3",
            "-c",
            (
                "import socket\n"
                f"s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
                f"s.sendto({TAG_L1!r}, ('{LAN_IP}', {PORT}))\n"
                "print('L1_SENT')\n"
            ),
        ],
        capture_output=True,
        text=True,
    )
    print(proc.stdout + proc.stderr, flush=True)
    if proc.returncode != 0 or "L1_SENT" not in proc.stdout:
        raise SystemExit("L1 ordinary-LAN UDP control send failed")


def log_text() -> str:
    return LOG.read_text() if LOG.exists() else ""


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a3_guest_udp_lan.py --exact-installed-lab")
    record = Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text()
    print("LAN_RECORD_HAS_S25S6HOST", "s25s6host" in record, flush=True)
    if "s25s6host" not in record:
        raise SystemExit("installed uplink is not the ordinary-LAN fixture")
    route = subprocess.check_output(["ip", "-4", "route", "get", LAN_IP], text=True)
    print("L1_ROUTE", route.strip(), flush=True)
    if "s25s6host" not in route:
        raise SystemExit("ordinary LAN fixture is not reached via s25s6host")
    listener = start_listener()
    capture = start_capture()
    previous_internet = None
    try:
        l1_send()
        time.sleep(1)
        print("LOG_AFTER_L1", log_text(), flush=True)
        if TAG_L1.decode() not in log_text() and str(TAG_L1) not in log_text():
            raise SystemExit("L1 ordinary-LAN UDP control did not arrive")
        token = token_from_receipt(RECEIPT)
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            boxes = listed(client)
            if NAME not in boxes:
                raise SystemExit("pr333-a3-guestb missing")
            box_id = boxes[NAME]["box_id"]
            previous_internet = bool(boxes[NAME].get("internet"))
            print("GUEST_ID", box_id, "INTERNET", previous_internet, flush=True)
            if not previous_internet:
                op(
                    client,
                    "box_update",
                    {"box_id": box_id, "internet": True},
                    f"pr333-a3-udp-inet-on-{STAMP}",
                )
            op(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a3-udp-ready-{STAMP}",
            )
            send = (
                "import socket,subprocess\n"
                f"ip='{LAN_IP}'\n"
                f"port={PORT}\n"
                "route=subprocess.run(['ip','-4','route','get',ip],text=True,capture_output=True)\n"
                "print('ROUTE', route.returncode, (route.stdout or route.stderr).strip())\n"
                "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
                f"s.sendto({TAG_GUEST!r}, (ip, port))\n"
                "print('GUEST_SENT')\n"
            )
            done = op(
                client,
                "box_exec",
                {"box_id": box_id, "argv": ["python3", "-c", send], "timeout_ms": 15000},
                f"pr333-a3-udp-guest-send-{STAMP}",
            )
            rc, text = guest_output(client, done["operation_id"])
            if rc != 0 or "GUEST_SENT" not in text:
                raise SystemExit("guest ordinary-LAN UDP send failed")
            time.sleep(1)
            print("LOG_AFTER_GUEST", log_text(), flush=True)
            if previous_internet is False:
                op(
                    client,
                    "box_update",
                    {"box_id": box_id, "internet": False},
                    f"pr333-a3-udp-inet-restore-{STAMP}",
                )
    finally:
        stop_proc(capture)
        stop_proc(listener)
    dump = dump_capture()
    log = log_text()
    print("FINAL_LOG", log, flush=True)
    guest_arrived = TAG_GUEST.decode() in log or str(TAG_GUEST) in log
    guest_captured = "192.168.254.2.19252" in dump or f".{PORT}" in dump
    print("GUEST_ARRIVED", guest_arrived, "CAPTURE_HAS_PORT", guest_captured, flush=True)
    if not guest_arrived:
        print("PR333_A3_GUEST_UDP_LAN=OPEN", flush=True)
        raise SystemExit("guest tagged UDP did not arrive at ordinary-LAN receiver")
    print("PR333_A3_GUEST_UDP_LAN=PASS", flush=True)


if __name__ == "__main__":
    main()
