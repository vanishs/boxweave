#!/usr/bin/env python3
"""Remaining A3 ordinary-LAN rows on the d1f5cb76 lab.

Covers bidirectional UDP echo, gateway DNS, confirmed Peer, loopback
Forward, repeat disable, and stopped Box internet update. Pins the
installed d1f5 binary. Does not claim IPv6 or public WAN coverage.
Does not edit conntrack or nftables.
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
SIBLING = "pr333-d1f5-a3s"
LAN_IP = "192.168.254.2"
UDP_PORT = 19262
PEER_PORT = 18141
FWD_GUEST_PORT = 18142
FWD_HOST_PORT = 18143
STAMP = "20261222d1f5r2"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
PIN_FILE = Path("/root/pr333/candidate.sha")
HELPER = Path("/root/pr333/lan_installed_https.py")
HELPER_SHA = "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
LOG_DIR = Path("/root/pr333/a3-remaining-d1f5-r2")
UDP_LOG = LOG_DIR / "udp-recv.log"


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


def guest_ip(client: LoopbackMCP, box_id: str, stamp: str) -> str:
    code, text, _ = guest(client, box_id, ["bash", "-lc", "ip -4 -o addr show dev eth0"], stamp)
    if code != 0:
        raise SystemExit("guest IPv4 read failed")
    for part in text.split():
        if "/" in part and part.split("/")[0].count(".") == 3:
            return part.split("/")[0]
    raise SystemExit("guest IPv4 missing")


def conntrack_src(src: str, label: str) -> str:
    proc = subprocess.run(["conntrack", "-L", "-f", "ipv4", "-s", src], capture_output=True, text=True)
    text = (proc.stdout or "") + (proc.stderr or "")
    print(f"CONNTRACK_{label}_RC", proc.returncode, flush=True)
    print(f"CONNTRACK_{label}", text, flush=True)
    return text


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


def start_udp_echo() -> subprocess.Popen:
    LOG_DIR.mkdir(mode=0o700, exist_ok=True)
    script = (
        "import socket,time\n"
        f"s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
        f"s.bind(('{LAN_IP}', {UDP_PORT}))\n"
        "open('/root/pr333/a3-remaining-d1f5-r2/udp-recv.log','w').write('BOUND\\n')\n"
        "while True:\n"
        "    data, addr = s.recvfrom(256)\n"
        "    line=f'RECV {time.time_ns()} {addr[0]} {addr[1]} {data.decode(\"ascii\",\"replace\")}\\n'\n"
        "    open('/root/pr333/a3-remaining-d1f5-r2/udp-recv.log','a').write(line)\n"
        "    s.sendto(b'ECHO '+data, addr)\n"
    )
    proc = subprocess.Popen(
        ["ip", "netns", "exec", "s25simwan6", "python3", "-c", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(30):
        if UDP_LOG.exists() and "BOUND" in UDP_LOG.read_text():
            print("UDP_ECHO_BOUND", proc.pid, flush=True)
            return proc
        time.sleep(0.1)
    raise SystemExit("UDP echo did not bind")


def udp_exchange(dst: str, payload: str, timeout: float = 2.0) -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(payload.encode("ascii"), (dst, UDP_PORT))
        data, _ = sock.recvfrom(256)
        return data.decode("ascii", "replace")
    except OSError as exc:
        return f"UDP_FAIL {type(exc).__name__}"
    finally:
        sock.close()


def guest_udp(client: LoopbackMCP, box_id: str, payload: str, key: str) -> tuple[int, str]:
    code_py = (
        "import socket\n"
        f"s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
        "s.settimeout(2)\n"
        f"s.sendto({payload!r}.encode(), ('{LAN_IP}', {UDP_PORT}))\n"
        "try:\n"
        "    data,_=s.recvfrom(256)\n"
        "    print('UDP_ECHO', data.decode())\n"
        "except Exception as exc:\n"
        "    print('UDP_FAIL', type(exc).__name__)\n"
    )
    code, text, _ = guest(client, box_id, ["python3", "-c", code_py], key)
    return code, text


def recv_has(payload: str) -> bool:
    return UDP_LOG.exists() and payload in UDP_LOG.read_text()


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a3_remaining.py --exact-installed-lab")
    pin_build()
    pin = live_pin()
    print("LAN_PIN", pin, flush=True)
    token = token_from_receipt(RECEIPT)
    echo = start_udp_echo()
    results = {}
    try:
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            boxes = listed(client)
            if GUEST not in boxes or SIBLING not in boxes:
                raise SystemExit("stream guest or sibling missing")
            guest_id = boxes[GUEST]["box_id"]
            sibling_id = boxes[SIBLING]["box_id"]
            print("GUEST_ID", guest_id, "SIBLING_ID", sibling_id, flush=True)
            if boxes[GUEST].get("internet") is not True:
                op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-rem-on0-{STAMP}")
            gip = guest_ip(client, guest_id, f"pr333-a3-rem-gip-{STAMP}")
            sip = guest_ip(client, sibling_id, f"pr333-a3-rem-sip-{STAMP}")
            print("GUEST_IP", gip, "SIBLING_IP", sip, flush=True)

            code, text = guest_udp(client, guest_id, "guest-on-1", f"pr333-a3-udp-on-{STAMP}")
            live = conntrack_src(gip, "UDP_LIVE")
            (LOG_DIR / "conntrack-udp-live.txt").write_text(live)
            l1_echo = udp_exchange(LAN_IP, "l1-on-1")
            print("L1_UDP_ON", l1_echo, flush=True)
            results["udp_on"] = code == 0 and "UDP_ECHO ECHO guest-on-1" in text and recv_has("guest-on-1")
            results["udp_l1_on"] = l1_echo == "ECHO l1-on-1"

            off = op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-udp-off-{STAMP}")
            print("UDP_DISABLE", off["operation_id"], flush=True)
            after = conntrack_src(gip, "UDP_AFTER")
            (LOG_DIR / "conntrack-udp-after.txt").write_text(after)
            code, text = guest_udp(client, guest_id, "guest-off-1", f"pr333-a3-udp-offsend-{STAMP}")
            time.sleep(0.5)
            l1_echo = udp_exchange(LAN_IP, "l1-off-1")
            print("L1_UDP_OFF", l1_echo, flush=True)
            print("UDP_LOG", UDP_LOG.read_text(), flush=True)
            results["udp_off_guest"] = "UDP_FAIL" in text and not recv_has("guest-off-1")
            results["udp_off_l1"] = l1_echo == "ECHO l1-off-1"
            if not l1_allow(pin):
                raise SystemExit("L1 HTTPS control failed during UDP denial")

            dns_py = (
                "import socket\n"
                "q=b'\\x12\\x34\\x01\\x00\\x00\\x01\\x00\\x00\\x00\\x00\\x00\\x00\\x07example\\x03com\\x00\\x00\\x01\\x00\\x01'\n"
                "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
                "s.settimeout(2)\n"
                "s.sendto(q, ('10.140.137.1', 53))\n"
                "try:\n"
                "    data,_=s.recvfrom(512)\n"
                "    print('DNS_REPLY', len(data), data[:4].hex())\n"
                "except Exception as exc:\n"
                "    print('DNS_FAIL', type(exc).__name__)\n"
            )
            code, text, dns_op = guest(client, guest_id, ["python3", "-c", dns_py], f"pr333-a3-dns-off-{STAMP}")
            print("DNS_OP", dns_op, flush=True)
            results["dns_off"] = "DNS_REPLY" in text

            op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-udp-reon-{STAMP}")
            code, text = guest_udp(client, guest_id, "guest-reon-1", f"pr333-a3-udp-reonsend-{STAMP}")
            results["udp_reon"] = "UDP_ECHO ECHO guest-reon-1" in text

            op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-repeat-off1-{STAMP}")
            code, text = https(client, guest_id, "deny", pin, f"pr333-a3-repeat-deny1-{STAMP}")
            results["repeat_deny1"] = code == 0 and "TCP_UNREACHABLE" in text
            op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-repeat-off2-{STAMP}")
            code, text = https(client, guest_id, "deny", pin, f"pr333-a3-repeat-deny2-{STAMP}")
            results["repeat_deny2"] = code == 0 and "TCP_UNREACHABLE" in text
            if not l1_allow(pin):
                raise SystemExit("L1 HTTPS control failed during repeat disable")
            op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-repeat-on-{STAMP}")
            code, text = https(client, guest_id, "allow", pin, f"pr333-a3-repeat-allow-{STAMP}")
            results["repeat_allow"] = code == 0 and "PINNED_HTTPS_OK" in text

            listen = (
                "import socket,threading,time\n"
                "s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
                f"s.bind(('0.0.0.0', {PEER_PORT})); s.listen(8)\n"
                "def serve():\n"
                "    while True:\n"
                "        c,_=s.accept(); c.sendall(b'PEEROK'); c.close()\n"
                "threading.Thread(target=serve, daemon=True).start()\n"
                "print('PEER_LISTEN', flush=True)\n"
                "time.sleep(30)\n"
            )
            guest(client, sibling_id, ["python3", "-c", listen.replace("time.sleep(30)", "time.sleep(1); print('SIB_READY')")], f"pr333-a3-peer-listen-prep-{STAMP}")
            start_listen = (
                "import subprocess,sys; p=subprocess.Popen(['python3','-c',"
                + json.dumps(listen)
                + "], stdout=open('/tmp/pr333-a3-peer-listen.log','w'), stderr=subprocess.STDOUT, start_new_session=True); print('PEER_PID', p.pid)"
            )
            guest(client, sibling_id, ["python3", "-c", start_listen], f"pr333-a3-peer-listen-{STAMP}")
            time.sleep(0.5)
            probe = (
                "import socket\n"
                f"s=socket.socket(); s.settimeout(2)\n"
                "try:\n"
                f"    s.connect(('{sip}', {PEER_PORT})); print('PEER_TCP', s.recv(16).decode())\n"
                "except Exception as exc:\n"
                "    print('PEER_FAIL', type(exc).__name__)\n"
            )
            code, text, _ = guest(client, guest_id, ["python3", "-c", probe], f"pr333-a3-peer-nogrant-{STAMP}")
            results["peer_nogrant"] = "PEER_FAIL" in text
            op(
                client,
                "box_peer_set",
                {"source_box_id": guest_id, "target_box_id": sibling_id, "allow": True},
                f"pr333-a3-peer-grant-{STAMP}",
            )
            code, text, _ = guest(client, guest_id, ["python3", "-c", probe], f"pr333-a3-peer-granted-{STAMP}")
            results["peer_granted"] = "PEER_TCP PEEROK" in text
            reverse = probe.replace(sip, gip)
            guest(client, guest_id, ["python3", "-c", start_listen], f"pr333-a3-peer-glisten-{STAMP}")
            time.sleep(0.5)
            code, text, _ = guest(client, sibling_id, ["python3", "-c", reverse], f"pr333-a3-peer-rev-nogrant-{STAMP}")
            results["peer_rev_nogrant"] = "PEER_FAIL" in text
            op(
                client,
                "box_peer_set",
                {"source_box_id": sibling_id, "target_box_id": guest_id, "allow": True},
                f"pr333-a3-peer-rev-grant-{STAMP}",
            )
            code, text, _ = guest(client, sibling_id, ["python3", "-c", reverse], f"pr333-a3-peer-rev-ok-{STAMP}")
            results["peer_rev"] = "PEER_TCP PEEROK" in text
            op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-peer-off-{STAMP}")
            code, text, _ = guest(client, guest_id, ["python3", "-c", probe], f"pr333-a3-peer-off-tcp-{STAMP}")
            results["peer_off"] = "PEER_TCP PEEROK" in text
            code, text = https(client, guest_id, "deny", pin, f"pr333-a3-peer-off-deny-{STAMP}")
            results["peer_off_deny"] = code == 0 and "TCP_UNREACHABLE" in text
            op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-peer-reon-{STAMP}")
            op(client, "box_peer_set", {"source_box_id": guest_id, "target_box_id": sibling_id, "allow": False}, f"pr333-a3-peer-revk1-{STAMP}")
            op(client, "box_peer_set", {"source_box_id": sibling_id, "target_box_id": guest_id, "allow": False}, f"pr333-a3-peer-revk2-{STAMP}")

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
                + "], stdout=open('/tmp/pr333-a3-fwd-listen.log','w'), stderr=subprocess.STDOUT, start_new_session=True); print('FWD_PID', p.pid)"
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
            rows = listed_fwd.get("forwards") or listed_fwd.get("items") or listed_fwd.get("endpoints") or []
            for row in rows:
                if int(row.get("listen_port") or 0) == FWD_HOST_PORT:
                    fwd_id = row.get("forward_id") or row.get("id")
            print("FORWARD_ID", fwd_id, "CREATE", created["operation_id"], flush=True)
            probe_fwd = subprocess.run(
                ["python3", "-c", f"import socket; s=socket.create_connection(('127.0.0.1',{FWD_HOST_PORT}),2); print(s.recv(16).decode()); s.close()"],
                capture_output=True,
                text=True,
            )
            print("FORWARD_L1", probe_fwd.returncode, probe_fwd.stdout, probe_fwd.stderr, flush=True)
            results["forward"] = probe_fwd.returncode == 0 and "FWDOK" in probe_fwd.stdout
            if not fwd_id:
                raise SystemExit("forward id missing after create")
            op(client, "endpoint_forward_delete", {"forward_id": fwd_id}, f"pr333-a3-fwd-del-{STAMP}")

            op(client, "box_stop", {"box_id": guest_id}, f"pr333-a3-stop-{STAMP}")
            stopped = op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-stopped-off-{STAMP}")
            print("STOPPED_DISABLE", stopped["operation_id"], flush=True)
            info = client.call("box_get", {"box_id": guest_id}).structured
            print("STOPPED_GET", json.dumps(info.get("box") or info, sort_keys=True), flush=True)
            op(client, "box_start", {"box_id": guest_id}, f"pr333-a3-start-{STAMP}")
            op(client, "box_wait_ready", {"box_id": guest_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a3-start-ready-{STAMP}")
            code, text = https(client, guest_id, "deny", pin, f"pr333-a3-stopped-deny-{STAMP}")
            results["stopped_deny"] = code == 0 and "TCP_UNREACHABLE" in text
            if not l1_allow(pin):
                raise SystemExit("L1 HTTPS control failed after stopped disable")
            op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-stopped-on-{STAMP}")
            code, text = https(client, guest_id, "allow", pin, f"pr333-a3-stopped-allow-{STAMP}")
            results["stopped_allow"] = code == 0 and "PINNED_HTTPS_OK" in text
    finally:
        echo.terminate()
        try:
            echo.wait(timeout=3)
        except subprocess.TimeoutExpired:
            echo.kill()
    print("RESULTS", json.dumps(results, sort_keys=True), flush=True)
    if not results or not all(results.values()):
        raise SystemExit("PR333_A3_REMAINING=FAIL")
    print("PR333_A3_REMAINING=PASS", flush=True)


if __name__ == "__main__":
    main()
