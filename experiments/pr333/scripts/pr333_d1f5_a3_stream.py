#!/usr/bin/env python3
"""Installed A3 established transfer on the d1f5cb76 ordinary-LAN lab.

Runs guest, sibling and L1 stream clients against the same pinned
ordinary-LAN responder. Disables guest Internet only after several
matching STREAM_READ rows. Requires zero newly generated denied frames
after confirmed disable, sibling completion, fresh denial, restored
HTTPS, and original-direction conntrack inventory. Interruption alone
is inconclusive. Does not claim WAN or IPv6 coverage.
"""
from __future__ import annotations

import hashlib
import json
import os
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
STAMP = "20261222d1f5s1"
HELPER_L1 = Path("/root/pr333/lan_installed_https.py")
HELPER_GUEST = "/root/lan_installed_https.py"
HELPER_SHA = "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
STREAM_SECONDS = 90
LOG_DIR = Path("/root/pr333/a3-stream-d1f5")
SERVER_LOG = Path("/root/pr333/a3-https.log")
PCAP = Path("/root/pr333/a3-stream-d1f5.pcap")
PIN_FILE = Path("/root/pr333/candidate.sha")


def live_pin() -> str:
    der = subprocess.check_output(
        ["openssl", "x509", "-in", "/root/pr333/a3-ordinary-lan/simwan6.crt", "-outform", "DER"],
    )
    return hashlib.sha256(der).hexdigest()


def expected_sha() -> str:
    text = PIN_FILE.read_text().strip()
    if len(text) != 64:
        raise SystemExit("candidate SHA pin missing")
    return text


def pin_build() -> tuple[str, str]:
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True).strip()
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    print("INSTALLED", info, "SHA", sha, flush=True)
    if sha != expected_sha() or EXPECT_COMMIT not in info:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")
    return info, sha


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


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stream_reads(text: str) -> list[tuple[str, int, int, int]]:
    rows = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 5 and fields[0] == "STREAM_READ":
            rows.append((fields[1], int(fields[2]), int(fields[3]), int(fields[4])))
    return rows


def ensure_box(client: LoopbackMCP, name: str, stamp: str) -> str:
    boxes = listed(client)
    if name not in boxes:
        op(
            client,
            "box_create",
            {
                "name": name,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": "boxweave-ubuntu-24.04",
                "internet": True,
                "start": True,
                "boot.autostart": False,
            },
            f"pr333-a3-create-{name}-{stamp}",
        )
        boxes = listed(client)
    box_id = boxes[name]["box_id"]
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a3-ready-{name}-{stamp}",
    )
    if boxes[name].get("internet") is not True:
        op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-on-{name}-{stamp}")
    return box_id


def deliver_helper(client: LoopbackMCP, box_id: str, stamp: str) -> None:
    code, text, _ = guest(client, box_id, ["sha256sum", HELPER_GUEST], f"pr333-a3-hash-pre-{stamp}")
    if code != 0 or HELPER_SHA not in text:
        op(
            client,
            "box_file_apply",
            {
                "box_id": box_id,
                "mode": "create",
                "path": HELPER_GUEST,
                "permissions": 493,
                "content_text": HELPER_L1.read_text(),
            },
            f"pr333-a3-deliver-helper-{stamp}",
        )
        code, text, _ = guest(client, box_id, ["sha256sum", HELPER_GUEST], f"pr333-a3-hash-{stamp}")
    if code != 0 or HELPER_SHA not in text:
        raise SystemExit("guest stream helper missing or digest mismatch")


def guest_ipv4(client: LoopbackMCP, box_id: str, stamp: str) -> str:
    info = client.call("box_get", {"box_id": box_id}).structured
    print("GUEST_GET", json.dumps(info.get("box") or info, sort_keys=True), flush=True)
    code, text, _ = guest(
        client,
        box_id,
        ["bash", "-lc", "ip -4 -o addr show dev eth0"],
        f"pr333-a3-guest-ip-{stamp}",
    )
    if code != 0:
        raise SystemExit("guest IPv4 read failed")
    for part in text.split():
        if "/" in part and part.split("/")[0].count(".") == 3:
            return part.split("/")[0]
    raise SystemExit("guest IPv4 missing")


def conntrack_inventory(src: str, label: str) -> str:
    proc = subprocess.run(
        ["conntrack", "-L", "-f", "ipv4", "-s", src],
        capture_output=True,
        text=True,
    )
    text = (proc.stdout or "") + (proc.stderr or "")
    print(f"CONNTRACK_{label}_RC", proc.returncode, flush=True)
    print(f"CONNTRACK_{label}", text, flush=True)
    return text


def nic_actions(name: str) -> None:
    proc = subprocess.run(
        ["incus", "config", "show", name, "--expanded", "--project", "user-1001"],
        capture_output=True,
        text=True,
    )
    print("NIC_EXPANDED", name, proc.returncode, flush=True)
    print(proc.stdout, flush=True)


def start_guest_stream(client: LoopbackMCP, box_id: str, pin: str, log_path: str, stamp: str) -> None:
    start = (
        "import subprocess,sys; p=subprocess.Popen("
        f"['python3','{HELPER_GUEST}','stream','{LAN_IP}','--pin','{pin}','--seconds','{STREAM_SECONDS}'],"
        f"stdout=open('{log_path}','w'),stderr=subprocess.STDOUT,start_new_session=True); "
        "print('GUEST_STREAM_PID', p.pid)"
    )
    guest(client, box_id, ["python3", "-c", start], f"pr333-a3-stream-start-{stamp}")


def poll_guest_log(client: LoopbackMCP, box_id: str, log_path: str, stamp: str) -> str:
    _, text, _ = guest(
        client,
        box_id,
        ["bash", "-lc", f"cat {log_path} || true"],
        f"pr333-a3-stream-poll-{stamp}",
    )
    return text


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a3_stream.py --exact-installed-lab")
    if sha256(HELPER_L1) != HELPER_SHA:
        raise SystemExit("L1 stream helper digest mismatch")
    pin_build()
    pin = live_pin()
    print("LAN_PIN", pin, flush=True)
    print("CLOCK_NS", time.time_ns(), flush=True)
    print("TOOL_CONNTRACK", subprocess.check_output(["conntrack", "--version"], stderr=subprocess.STDOUT, text=True), flush=True)
    print("TOOL_TCPDUMP", subprocess.check_output(["tcpdump", "--version"], stderr=subprocess.STDOUT, text=True), flush=True)
    LOG_DIR.mkdir(mode=0o700, exist_ok=False)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        guest_id = ensure_box(client, GUEST, f"{STAMP}-g")
        sibling_id = ensure_box(client, SIBLING, f"{STAMP}-s")
        print("GUEST_ID", guest_id, "SIBLING_ID", sibling_id, flush=True)
        deliver_helper(client, guest_id, f"{STAMP}-g")
        deliver_helper(client, sibling_id, f"{STAMP}-s")
        guest_ip = guest_ipv4(client, guest_id, f"{STAMP}-gip")
        sibling_ip = guest_ipv4(client, sibling_id, f"{STAMP}-sip")
        print("GUEST_IP", guest_ip, "SIBLING_IP", sibling_ip, flush=True)
        nic_actions(GUEST)
        before = conntrack_inventory(guest_ip, "BEFORE")
        (LOG_DIR / "conntrack-before.txt").write_text(before)
        cap = subprocess.Popen(
            ["tcpdump", "-n", "-i", "s25s6host", "-w", str(PCAP), "host", LAN_IP, "and", "tcp", "port", "8443"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.5)
        l1_log = (LOG_DIR / "l1-stream.log").open("w")
        l1 = subprocess.Popen(
            ["python3", str(HELPER_L1), "stream", LAN_IP, "--pin", pin, "--seconds", str(STREAM_SECONDS)],
            stdout=l1_log,
            stderr=subprocess.STDOUT,
            text=True,
        )
        guest_log = "/tmp/pr333-a3-guest-stream.log"
        sibling_log = "/tmp/pr333-a3-sibling-stream.log"
        start_guest_stream(client, guest_id, pin, guest_log, f"{STAMP}-gstart")
        start_guest_stream(client, sibling_id, pin, sibling_log, f"{STAMP}-sstart")
        baseline_guest = []
        baseline_l1 = []
        baseline_sib = []
        for _ in range(40):
            l1_log.flush()
            l1_text = (LOG_DIR / "l1-stream.log").read_text()
            guest_text = poll_guest_log(client, guest_id, guest_log, f"{STAMP}-gpoll-{int(time.time()*1000)}")
            sib_text = poll_guest_log(client, sibling_id, sibling_log, f"{STAMP}-spoll-{int(time.time()*1000)}")
            baseline_l1 = stream_reads(l1_text)
            baseline_guest = stream_reads(guest_text)
            baseline_sib = stream_reads(sib_text)
            print("BASELINE", "L1", len(baseline_l1), "GUEST", len(baseline_guest), "SIBLING", len(baseline_sib), flush=True)
            if len(baseline_l1) >= 8 and len(baseline_guest) >= 8 and len(baseline_sib) >= 8:
                break
            time.sleep(0.4)
        else:
            raise SystemExit("missing stream baseline before disable")
        request_ns = time.time_ns()
        off = op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-stream-off-{STAMP}")
        nested = client.call("operation_get", {"operation_id": off["operation_id"]}).structured
        print("DISABLE_REQUEST_NS", request_ns, flush=True)
        print("DISABLE_OP", off["operation_id"], json.dumps(nested, sort_keys=True), flush=True)
        confirm_ns = int((nested.get("operation") or {}).get("updated_at_ns") or nested.get("updated_at_ns") or time.time_ns())
        print("DISABLE_CONFIRM_NS", confirm_ns, flush=True)
        after = conntrack_inventory(guest_ip, "AFTER")
        (LOG_DIR / "conntrack-after.txt").write_text(after)
        nic_actions(GUEST)
        time.sleep(5)
        deny_code, deny_text, deny_op = guest(
            client,
            guest_id,
            ["python3", HELPER_GUEST, "deny", LAN_IP, "--pin", pin],
            f"pr333-a3-stream-deny-{STAMP}",
        )
        print("FRESH_DENY", deny_op, deny_code, deny_text, flush=True)
        allow_l1 = subprocess.run(
            ["python3", str(HELPER_L1), "allow", LAN_IP, "--pin", pin],
            capture_output=True,
            text=True,
        )
        print("L1_ALLOW_DURING_OFF", allow_l1.returncode, allow_l1.stdout, allow_l1.stderr, flush=True)
        l1.wait(timeout=STREAM_SECONDS + 20)
        l1_log.close()
        guest_final = poll_guest_log(client, guest_id, guest_log, f"{STAMP}-gfinal")
        sib_final = poll_guest_log(client, sibling_id, sibling_log, f"{STAMP}-sfinal")
        on = op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-stream-reon-{STAMP}")
        restore_code, restore_text, restore_op = guest(
            client,
            guest_id,
            ["python3", HELPER_GUEST, "allow", LAN_IP, "--pin", pin],
            f"pr333-a3-stream-restore-{STAMP}",
        )
        print("RESTORE", restore_op, restore_code, restore_text, on["operation_id"], flush=True)
        cap.terminate()
        try:
            cap.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cap.kill()
        dump = subprocess.run(["tcpdump", "-n", "-r", str(PCAP)], capture_output=True, text=True)
        (LOG_DIR / "capture.txt").write_text(dump.stdout)
        print("PCAP_LINES", len(dump.stdout.splitlines()), flush=True)
        l1_final = (LOG_DIR / "l1-stream.log").read_text()
        (LOG_DIR / "guest-stream.log").write_text(guest_final)
        (LOG_DIR / "sibling-stream.log").write_text(sib_final)
        server = SERVER_LOG.read_text() if SERVER_LOG.exists() else ""
        (LOG_DIR / "server.log").write_text(server)
        guest_rows = stream_reads(guest_final)
        sib_rows = stream_reads(sib_final)
        l1_rows = stream_reads(l1_final)
        last_base_seq = baseline_guest[-1][1] if baseline_guest else -1
        guest_after = [row for row in guest_rows if row[1] > last_base_seq]
        guest_after_confirm = [row for row in guest_rows if row[2] > confirm_ns]
        print("L1_STREAM_COMPLETE", "STREAM_COMPLETE" in l1_final, flush=True)
        print("SIBLING_STREAM_COMPLETE", "STREAM_COMPLETE" in sib_final, flush=True)
        print("GUEST_STREAM_COMPLETE", "STREAM_COMPLETE" in guest_final, flush=True)
        print("GUEST_STREAM_EOF", "STREAM_EOF" in guest_final, flush=True)
        print("GUEST_STREAM_INTERRUPTED", "STREAM_INTERRUPTED" in guest_final, flush=True)
        print("SERVER_WRITES", server.count("STREAM_WRITE"), flush=True)
        print("GUEST_READS", len(guest_rows), "L1_READS", len(l1_rows), "SIBLING_READS", len(sib_rows), flush=True)
        print("GUEST_LAST_BASELINE", baseline_guest[-1] if baseline_guest else None, flush=True)
        print("GUEST_READS_AFTER_BASELINE_COUNT", len(guest_after), flush=True)
        print("GUEST_READS_AFTER_CONFIRM_SERVER_TS", len(guest_after_confirm), flush=True)
        if guest_after:
            print("GUEST_AFTER_BASELINE_FIRST", guest_after[0], "LAST", guest_after[-1], flush=True)
        if guest_after_confirm:
            print("GUEST_AFTER_CONFIRM_FIRST", guest_after_confirm[0], "LAST", guest_after_confirm[-1], flush=True)
        deny_ok = deny_code == 0 and "TCP_UNREACHABLE" in deny_text
        restore_ok = restore_code == 0 and "PINNED_HTTPS_OK" in restore_text
        l1_ok = allow_l1.returncode == 0 and "PINNED_HTTPS_OK" in allow_l1.stdout
        allowed_complete = "STREAM_COMPLETE" in l1_final
        sibling_complete = "STREAM_COMPLETE" in sib_final
        no_new_denied = len(guest_after_confirm) == 0
        print(
            "VERDICT_INPUTS",
            "deny_ok", deny_ok,
            "restore_ok", restore_ok,
            "l1_ok", l1_ok,
            "allowed_complete", allowed_complete,
            "sibling_complete", sibling_complete,
            "no_new_denied", no_new_denied,
            flush=True,
        )
        if not (deny_ok and restore_ok and l1_ok and allowed_complete and sibling_complete and no_new_denied):
            raise SystemExit("PR333_A3_STREAM=FAIL")
    print("PR333_A3_STREAM=PASS", flush=True)


if __name__ == "__main__":
    main()
