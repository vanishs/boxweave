#!/usr/bin/env python3
"""A7 allowed-path preflight on the retained d1f5 ordinary-LAN lab.

Uses the d788c2e4 lan_boot_observer.py and lan_boot_check.py helpers.
Retries guest HTTPS after enabling Internet so a short settle delay is
not treated as a missing allowed route. Restores denied policy even if
preflight fails. Does not reboot any controller, change AppArmor, probe
protected prefixes, or treat a same-controller namespace as an
independent surviving receiver.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
OBSERVER_SHA = "3a2588371b286015de91e5a02be7049d090863c7f509de9e313dbef950125c23"
CHECK_SHA = "d276f4f12701105058b1ec52c8ff2f9a69dd6d526830a6b582869e69b4f0f810"
GUEST = "pr333-d1f5-a3g"
RECEIVER = "192.168.254.2"
NS = "s25simwan6"
RECEIPT = "/root/pr333/a3.receipt"
HELPER_DIR = Path("/root/pr333/d788")
OBSERVER = HELPER_DIR / "lan_boot_observer.py"
CHECKER = HELPER_DIR / "lan_boot_check.py"
LOG_DIR = HELPER_DIR / "a7-preflight-r3"
PROTECTED = ("10.249.1.0/24", "fd42:13bd:c9f1:24a3::/64")
STAMP = "20261222d788a7r3"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def pin() -> None:
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True).strip()
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    print("INSTALLED", info, "SHA", sha, flush=True)
    if sha != EXPECT_SHA or EXPECT_COMMIT not in info:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")
    if sha256_file(OBSERVER) != OBSERVER_SHA or sha256_file(CHECKER) != CHECK_SHA:
        raise SystemExit("d788c2e4 helper digest mismatch")
    print("OBSERVER_SHA", OBSERVER_SHA, flush=True)
    print("CHECK_SHA", CHECK_SHA, flush=True)


def controller_boot() -> str:
    raw = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    digest = hashlib.sha256(raw.encode()).hexdigest()
    print("CONTROLLER_BOOT_SHA256", digest, flush=True)
    return digest


def listed(client: LoopbackMCP) -> dict:
    boxes = {}
    cursor = None
    while True:
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            boxes[box["name"]] = box
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def set_internet(client: LoopbackMCP, box_id: str, enabled: bool, key: str) -> dict:
    reply = client.call(
        "box_update",
        {
            "box_id": box_id,
            "internet": enabled,
            "idempotency_key": key,
            "work_ref": "pr333-a7",
            "agent_ref": "pr333-owner",
        },
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=120)
    print("INTERNET", enabled, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"internet toggle failed {done['operation_id']}")
    return done


def guest_cmd(argv: list[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
    return run(["incus", "--project", "user-1001", "exec", GUEST, "--", *argv], timeout=timeout)


def guest_https() -> int:
    proc = guest_cmd(
        [
            "curl",
            "-4",
            "-sS",
            "-o",
            "/dev/null",
            "-w",
            "%{http_code}",
            "--max-time",
            "12",
            "https://example.com",
        ],
        timeout=20,
    )
    print("GUEST_HTTPS_RC", proc.returncode, "CODE", (proc.stdout or "").strip(), flush=True)
    if proc.stderr:
        print("GUEST_HTTPS_ERR", proc.stderr.strip(), flush=True)
    return proc.returncode


def wait_allowed_route() -> None:
    ping = None
    https_rc = 1
    for attempt in range(1, 7):
        ping = guest_cmd(["ping", "-c", "1", "-W", "2", RECEIVER], timeout=10)
        print("GUEST_PING_ATTEMPT", attempt, "RC", ping.returncode, flush=True)
        https_rc = guest_https()
        if ping.returncode == 0 and https_rc == 0:
            print("ALLOWED_ROUTE", "PASS", flush=True)
            return
        time.sleep(2)
    route = guest_cmd(["ip", "route"], timeout=10)
    print("GUEST_ROUTE", (route.stdout or "").strip(), flush=True)
    dns = guest_cmd(["getent", "ahosts", "example.com"], timeout=10)
    print("GUEST_DNS_RC", dns.returncode, (dns.stdout or "").strip(), flush=True)
    raise SystemExit("guest allowed route failed after enabling Internet")


def restore_deny(client: LoopbackMCP, box_id: str) -> None:
    current = listed(client).get(GUEST) or {}
    if current.get("internet") is not False:
        set_internet(client, box_id, False, f"pr333-d788-a7-deny-{STAMP}")
    confirmed = listed(client).get(GUEST) or {}
    print("INTERNET_AFTER", confirmed.get("internet"), flush=True)
    https_rc = guest_https()
    ping = guest_cmd(["ping", "-c", "1", "-W", "2", RECEIVER], timeout=10)
    print("GUEST_PING_AFTER_DENY", ping.returncode, flush=True)
    if confirmed.get("internet") is not False or https_rc == 0:
        raise SystemExit("denied policy was not restored")
    print("DENY_RESTORED", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-ordinary-lan-lab"]:
        raise SystemExit("usage: pr333_d788_a7_preflight_r3.py --exact-ordinary-lan-lab")
    pin()
    boot = controller_boot()
    print("PLACEMENT_CONTROLLER", "pr333-d1f5-a3w", "boot", boot, flush=True)
    print("PLACEMENT_RECEIVER", "s25simwan6 on same controller", RECEIVER, flush=True)
    print("PLACEMENT_CONTROL", "none independent; reboot skipped", flush=True)
    print("PROTECTED", PROTECTED, flush=True)
    ping = run(["ping", "-c", "1", "-W", "2", RECEIVER])
    print("L1_PING_RC", ping.returncode, flush=True)
    if ping.returncode != 0:
        raise SystemExit("ordinary LAN receiver is not reachable from L1")
    LOG_DIR.mkdir(mode=0o700, exist_ok=True)
    client = LoopbackMCP(token=token_from_receipt(RECEIPT), allow_mutations=True, timeout=60)
    client.connect()
    boxes = listed(client)
    guest = boxes.get(GUEST)
    if not guest:
        raise SystemExit("guest missing")
    guest_id = guest["box_id"]
    print("GUEST_ID", guest_id, "INTERNET_BEFORE", guest.get("internet"), flush=True)
    allow_id = secrets.token_hex(16)
    deny_id = secrets.token_hex(16)
    port = 18000 + (int(allow_id[:4], 16) % 1000)
    print("ALLOW_ID", allow_id, "DENY_ID", deny_id, "PORT", port, flush=True)
    positive = LOG_DIR / "positive.jsonl"
    positive_guest = LOG_DIR / "positive-guest.jsonl"
    observer = None
    guest_proc = None
    preflight_rc = 2
    preflight_err = ""
    try:
        if guest.get("internet") is not True:
            set_internet(client, guest_id, True, f"pr333-d788-a7-on-{STAMP}")
        wait_allowed_route()
        push = run(
            [
                "incus",
                "--project",
                "user-1001",
                "file",
                "push",
                str(OBSERVER),
                f"{GUEST}/root/lan_boot_observer.py",
                "--mode",
                "0755",
            ]
        )
        print("GUEST_PUSH_RC", push.returncode, flush=True)
        if push.returncode != 0:
            raise SystemExit(push.stderr or "guest helper push failed")
        guest_hash = guest_cmd(["sha256sum", "/root/lan_boot_observer.py"], timeout=10)
        print("GUEST_OBSERVER", (guest_hash.stdout or "").strip(), flush=True)
        if OBSERVER_SHA not in (guest_hash.stdout or ""):
            raise SystemExit("guest observer digest mismatch")
        observer = subprocess.Popen(
            [
                "ip",
                "netns",
                "exec",
                NS,
                "python3",
                str(OBSERVER),
                "observe",
                RECEIVER,
                str(port),
                allow_id,
                "--seconds",
                "20",
            ],
            stdout=positive.open("w"),
            stderr=subprocess.PIPE,
            text=True,
        )
        time.sleep(0.4)
        guest_proc = subprocess.Popen(
            [
                "incus",
                "--project",
                "user-1001",
                "exec",
                GUEST,
                "--",
                "python3",
                "/root/lan_boot_observer.py",
                "forbidden",
                RECEIVER,
                str(port),
                allow_id,
                "--seconds",
                "5",
            ],
            stdout=positive_guest.open("w"),
            stderr=subprocess.PIPE,
            text=True,
        )
        guest_out, guest_err = guest_proc.communicate(timeout=20)
        print("GUEST_SEND_RC", guest_proc.returncode, flush=True)
        if guest_err:
            print("GUEST_SEND_ERR", guest_err.strip(), flush=True)
        obs_rc = observer.wait(timeout=25)
        obs_err = observer.stderr.read() if observer.stderr else ""
        print("OBSERVER_RC", obs_rc, flush=True)
        if obs_err:
            print("OBSERVER_ERR", obs_err.strip(), flush=True)
        print("POSITIVE_OBSERVER", positive.read_text(), flush=True)
        print("POSITIVE_GUEST", positive_guest.read_text(), flush=True)
        check = run(
            [
                "python3",
                str(CHECKER),
                "--preflight",
                "--controller-boot-sha256",
                boot,
                "--positive",
                str(positive),
                str(positive_guest),
                RECEIVER,
                str(port),
                allow_id,
                deny_id,
            ]
        )
        preflight_rc = check.returncode
        preflight_err = (check.stderr or "").strip() or (check.stdout or "").strip()
        print("PREFLIGHT_RC", preflight_rc, flush=True)
        print("PREFLIGHT_STDOUT", (check.stdout or "").strip(), flush=True)
        print("PREFLIGHT_STDERR", (check.stderr or "").strip(), flush=True)
        print("REBOOT", "SKIPPED", flush=True)
    finally:
        if guest_proc is not None and guest_proc.poll() is None:
            guest_proc.kill()
        if observer is not None and observer.poll() is None:
            observer.kill()
        restore_deny(client, guest_id)
    if preflight_rc == 0:
        print("PR333_A7_PREFLIGHT=UNEXPECTED_PASS", flush=True)
        raise SystemExit("same-controller receiver should not pass independent preflight")
    if "receiver shares controller boot identity" in preflight_err or "A7_INCOMPLETE" in preflight_err:
        print("PR333_A7_PREFLIGHT=BLOCKED_SHARED_RECEIVER", flush=True)
        return
    print("PR333_A7_PREFLIGHT=INCOMPLETE", preflight_err, flush=True)
    raise SystemExit(preflight_rc or 1)


if __name__ == "__main__":
    main()
