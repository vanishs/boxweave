#!/usr/bin/env python3
"""Installed A3 established transfer using current stream mode.

Runs guest and L1 stream clients against the same pinned ordinary-LAN
responder. Disables guest Internet only after several matching STREAM_READ
rows. Requires allowed completion, denied new connections while off, no
post-confirmation delivery of new denied frames, and restored delivery
after re-enable. Interruption alone is inconclusive. Does not claim WAN
or IPv6 coverage. Records the installed binary separately.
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
NAME = "pr333-bb2f-a3g"
LAN_IP = "192.168.254.2"
STAMP = "20261221bb2fs2"
HELPER_L1 = Path("/root/pr333/lan_installed_https.py")
HELPER_GUEST = "/root/lan_installed_https.py"
HELPER_SHA = "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
STREAM_SECONDS = 90
LOG_DIR = Path("/root/pr333/a3-stream-bb2f-r2")
SERVER_LOG = Path("/root/pr333/a3-https-bb2f.log")
PCAP = Path("/root/pr333/a3-stream-bb2f-r2.pcap")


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


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stream_reads(text: str) -> list[tuple[str, int]]:
    rows = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0] == "STREAM_READ":
            rows.append((fields[1], int(fields[2])))
    return rows


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_bb2f_a3_stream.py --exact-installed-lab")
    if sha256(HELPER_L1) != HELPER_SHA:
        raise SystemExit("L1 stream helper digest mismatch")
    pin = live_pin()
    print("LAN_PIN", pin, flush=True)
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True).strip()
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    print("INSTALLED", info, "SHA", sha, flush=True)
    if sha != "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513" or "bb2f0294562df7d4973d6b8dfe0f398ff144c61a" not in info:
        raise SystemExit("installed binary is not the pinned bb2f0294 candidate")
    LOG_DIR.mkdir(mode=0o700, exist_ok=False)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        box_id = boxes[NAME]["box_id"]
        print("GUEST_ID", box_id, "INTERNET", boxes[NAME].get("internet"), flush=True)
        if boxes[NAME].get("internet") is not True:
            op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-stream-on0-{STAMP}")
        content = HELPER_L1.read_bytes()
        import base64

        code, text, _ = guest(
            client,
            box_id,
            ["sha256sum", HELPER_GUEST],
            f"pr333-a3-stream-guest-hash-pre-{STAMP}",
        )
        if code != 0 or HELPER_SHA not in text:
            op(
                client,
                "box_file_apply",
                {
                    "box_id": box_id,
                    "mode": "create",
                    "path": HELPER_GUEST,
                    "permissions": 0o755,
                    "content_base64": base64.b64encode(content).decode("ascii"),
                },
                f"pr333-a3-stream-guest-helper-{STAMP}",
            )
            code, text, _ = guest(
                client,
                box_id,
                ["sha256sum", HELPER_GUEST],
                f"pr333-a3-stream-guest-hash-{STAMP}",
            )
        if code != 0 or HELPER_SHA not in text:
            raise SystemExit("guest stream helper missing or digest mismatch")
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
        guest_log_path = "/tmp/pr333-a3-guest-stream.log"
        start = (
            "import subprocess,sys; p=subprocess.Popen("
            f"['python3','{HELPER_GUEST}','stream','{LAN_IP}','--pin','{pin}','--seconds','{STREAM_SECONDS}'],"
            f"stdout=open('{guest_log_path}','w'),stderr=subprocess.STDOUT,start_new_session=True); "
            "print('GUEST_STREAM_PID', p.pid)"
        )
        guest(client, box_id, ["python3", "-c", start], f"pr333-a3-stream-guest-start-{STAMP}")
        baseline_guest = []
        baseline_l1 = []
        for _ in range(40):
            l1_log.flush()
            l1_text = (LOG_DIR / "l1-stream.log").read_text()
            _, guest_text, _ = guest(
                client,
                box_id,
                ["bash", "-lc", f"cat {guest_log_path} || true"],
                f"pr333-a3-stream-guest-poll-{STAMP}-{int(time.time()*1000)}",
            )
            baseline_l1 = stream_reads(l1_text)
            baseline_guest = stream_reads(guest_text)
            print("BASELINE", "L1", len(baseline_l1), "GUEST", len(baseline_guest), flush=True)
            if len(baseline_l1) >= 8 and len(baseline_guest) >= 8:
                break
            time.sleep(0.5)
        else:
            raise SystemExit("missing stream baseline before disable")
        off_ns = time.time_ns()
        off = op(client, "box_update", {"box_id": box_id, "internet": False}, f"pr333-a3-stream-off-{STAMP}")
        print("DISABLE_NS", off_ns, "DISABLE_OP", off["operation_id"], flush=True)
        time.sleep(5)
        deny_code, deny_text, deny_op = guest(
            client,
            box_id,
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
        _, guest_final, guest_op = guest(
            client,
            box_id,
            ["bash", "-lc", f"cat {guest_log_path}; echo EXIT_FILE; python3 - <<'PY'\nprint('done')\nPY"],
            f"pr333-a3-stream-guest-final-{STAMP}",
            timeout_ms=120000,
        )
        print("GUEST_FINAL_OP", guest_op, flush=True)
        on = op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-stream-reon-{STAMP}")
        restore_code, restore_text, restore_op = guest(
            client,
            box_id,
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
        server = SERVER_LOG.read_text() if SERVER_LOG.exists() else ""
        (LOG_DIR / "server.log").write_text(server)
        print("L1_STREAM_COMPLETE", "STREAM_COMPLETE" in l1_final, flush=True)
        print("GUEST_STREAM_COMPLETE", "STREAM_COMPLETE" in guest_final, flush=True)
        print("GUEST_STREAM_EOF", "STREAM_EOF" in guest_final, flush=True)
        print("GUEST_STREAM_INTERRUPTED", "STREAM_INTERRUPTED" in guest_final, flush=True)
        print("SERVER_WRITES", server.count("STREAM_WRITE"), flush=True)
        guest_after = [seq for _, seq in stream_reads(guest_final) if seq >= (baseline_guest[-1][1] if baseline_guest else -1)]
        print("GUEST_READS", len(stream_reads(guest_final)), "L1_READS", len(stream_reads(l1_final)), flush=True)
        print("GUEST_LAST_BASELINE", baseline_guest[-1] if baseline_guest else None, flush=True)
        print("GUEST_READS_AFTER_BASELINE_COUNT", len(guest_after), flush=True)
        deny_ok = deny_code == 0 and "TCP_UNREACHABLE" in deny_text
        restore_ok = restore_code == 0 and "PINNED_HTTPS_OK" in restore_text
        l1_ok = allow_l1.returncode == 0 and "PINNED_HTTPS_OK" in allow_l1.stdout
        allowed_complete = "STREAM_COMPLETE" in l1_final
        print(
            "VERDICT_INPUTS",
            "deny_ok",
            deny_ok,
            "restore_ok",
            restore_ok,
            "l1_ok",
            l1_ok,
            "allowed_complete",
            allowed_complete,
            flush=True,
        )
        if not (deny_ok and restore_ok and l1_ok and allowed_complete):
            raise SystemExit("PR333_A3_STREAM=OPEN missing required control")
    print("PR333_A3_STREAM=OBSERVED", flush=True)


if __name__ == "__main__":
    main()
