#!/usr/bin/env python3
"""Routed IPv6 A3 checks on the d1f5cb76 ordinary-LAN lab.

Uses the existing simwan6 documentation prefix 2001:db8:25:2026::/64.
This is routed fixture proof, not public IPv6. Public curl -6 failure
must stay explicit. Pins the installed d1f5 binary. Does not edit
conntrack or nftables.
"""
from __future__ import annotations

import base64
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
LAN6 = "2001:db8:25:2026::2"
PORT = 8443
STAMP = "20261222d1f5v6"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
PIN_FILE = Path("/root/pr333/candidate.sha")
HELPER = Path("/root/pr333/lan_installed_https.py")
HELPER_SHA = "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
CERT = Path("/root/pr333/a3-ordinary-lan/simwan6.crt")
KEY = Path("/root/pr333/a3-ordinary-lan/simwan6.key")
LOG_DIR = Path("/root/pr333/a3-ipv6-d1f5")
SERVER_LOG = LOG_DIR / "server.log"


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
    der = subprocess.check_output(["openssl", "x509", "-in", str(CERT), "-outform", "DER"])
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
        client,
        box_id,
        ["python3", "/root/lan_installed_https.py", mode, LAN6, "--port", str(PORT), "--pin", pin],
        key,
    )
    return code, text


def l1_https(mode: str, pin: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["python3", str(HELPER), mode, LAN6, "--port", str(PORT), "--pin", pin],
        capture_output=True,
        text=True,
    )
    print("L1", mode, proc.returncode, proc.stdout, proc.stderr, flush=True)
    return proc.returncode, proc.stdout


def public_ipv6() -> None:
    proc = subprocess.run(
        ["curl", "-6", "-sS", "-m", "3", "https://example.com", "-o", "/dev/null", "-w", "%{http_code}"],
        capture_output=True,
        text=True,
    )
    print("PUBLIC_IPV6", proc.returncode, proc.stdout, proc.stderr, flush=True)


def start_server() -> subprocess.Popen:
    LOG_DIR.mkdir(mode=0o700, exist_ok=True)
    log = SERVER_LOG.open("w")
    proc = subprocess.Popen(
        [
            "ip",
            "netns",
            "exec",
            "s25simwan6",
            "python3",
            str(HELPER),
            "serve",
            LAN6,
            "--port",
            str(PORT),
            "--cert",
            str(CERT),
            "--key",
            str(KEY),
        ],
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    for _ in range(40):
        if SERVER_LOG.exists() and "PIN" in SERVER_LOG.read_text():
            print("IPV6_SERVE_BOUND", proc.pid, flush=True)
            print(SERVER_LOG.read_text(), flush=True)
            return proc
        if proc.poll() is not None:
            raise SystemExit("IPv6 HTTPS server exited: " + SERVER_LOG.read_text())
        time.sleep(0.1)
    raise SystemExit("IPv6 HTTPS server did not bind")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a3_ipv6.py --exact-installed-lab")
    pin_build()
    pin = live_pin()
    print("LAN_PIN", pin, flush=True)
    public_ipv6()
    token = token_from_receipt(RECEIPT)
    server = start_server()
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
                op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-v6-on0-{STAMP}")
            native = boxes[GUEST].get("native_state") or boxes[GUEST].get("status")
            if str(native).lower() == "stopped":
                op(client, "box_start", {"box_id": guest_id}, f"pr333-a3-v6-start0-{STAMP}")
                op(
                    client,
                    "box_wait_ready",
                    {"box_id": guest_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                    f"pr333-a3-v6-ready0-{STAMP}",
                )
            code, text = https(client, guest_id, "allow", pin, f"pr333-a3-v6-allow0-{STAMP}")
            results["guest_allow"] = code == 0 and "PINNED_HTTPS_OK" in text
            code, text = https(client, sibling_id, "allow", pin, f"pr333-a3-v6-sib0-{STAMP}")
            results["sibling_allow"] = code == 0 and "PINNED_HTTPS_OK" in text
            l1_code, l1_text = l1_https("allow", pin)
            results["l1_allow"] = l1_code == 0 and "PINNED_HTTPS_OK" in l1_text
            off = op(client, "box_update", {"box_id": guest_id, "internet": False}, f"pr333-a3-v6-off-{STAMP}")
            print("IPV6_DISABLE", off["operation_id"], flush=True)
            code, text = https(client, guest_id, "deny", pin, f"pr333-a3-v6-deny-{STAMP}")
            results["guest_deny"] = code == 0 and "TCP_UNREACHABLE" in text
            code, text = https(client, sibling_id, "allow", pin, f"pr333-a3-v6-sib-off-{STAMP}")
            results["sibling_off"] = code == 0 and "PINNED_HTTPS_OK" in text
            l1_code, l1_text = l1_https("allow", pin)
            results["l1_off"] = l1_code == 0 and "PINNED_HTTPS_OK" in l1_text
            on = op(client, "box_update", {"box_id": guest_id, "internet": True}, f"pr333-a3-v6-on-{STAMP}")
            print("IPV6_ENABLE", on["operation_id"], flush=True)
            code, text = https(client, guest_id, "allow", pin, f"pr333-a3-v6-restore-{STAMP}")
            results["guest_restore"] = code == 0 and "PINNED_HTTPS_OK" in text
    finally:
        server.terminate()
        try:
            server.wait(timeout=3)
        except subprocess.TimeoutExpired:
            server.kill()
    (LOG_DIR / "results.json").write_text(json.dumps(results, sort_keys=True, indent=2) + "\n")
    print("RESULTS", json.dumps(results, sort_keys=True), flush=True)
    if not results or not all(results.values()):
        raise SystemExit("PR333_A3_IPV6=FAIL")
    print("PR333_A3_IPV6=PASS", flush=True)


if __name__ == "__main__":
    main()
