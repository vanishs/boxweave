#!/usr/bin/env python3
"""PR #333 A2 guest-reboot continuous observer.

Observes the retained A2 pair inside one installed lab. The receiver
stays on the peer guest that is not rebooted. An independent control
guest remains up. Does not reboot the lab controller. Does not print
tokens.
"""
from __future__ import annotations

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import (  # noqa: E402
    APP,
    HTTP,
    NAME_A,
    NAME_B,
    PROJECT,
    RECEIPT,
    ensure_box,
    guest,
    instance_ipv4,
    listed_boxes,
    op,
    probe_local,
)

STAMP = "20261221j"
NAME_C = "pr333-a2-c"
OBSERVER = Path("/root/pr333/src/scripts/lan_boot_observer.py")
OBSERVER_SHA256 = "07e47445dc5d7b6c5f7ec008ba8e0f6f9815a6660b2b8b41cec84b2410d62b06"
TOKEN = "a91c70e4b2d84f16c8e35a70ffee2030"
PORT = 41255
WORKDIR = Path("/root/pr333/obs-a2-reboot-" + STAMP)
GUEST_OBS = "/root/lan_boot_observer.py"
UNIT = "pr333-a2-forbidden.service"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str], check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(argv, text=True, capture_output=True, timeout=timeout)
    if check and proc.returncode:
        raise SystemExit(
            "command failed: "
            + " ".join(argv[:8])
            + " rc="
            + str(proc.returncode)
            + " "
            + (proc.stderr or proc.stdout or "")[:300]
        )
    return proc


def incus_exec(name: str, argv: list[str], check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return run(["incus", "exec", name, "--project", PROJECT, "--", *argv], check=check, timeout=timeout)


def push_observer(name: str) -> None:
    dest = f"{name}{GUEST_OBS}"
    run(["incus", "file", "push", str(OBSERVER), dest, "--project", PROJECT, "--mode", "0644"])
    remote = incus_exec(name, ["sha256sum", GUEST_OBS]).stdout.split()[0]
    if remote != OBSERVER_SHA256:
        raise SystemExit(f"{name} observer digest mismatch {remote}")


def guest_boot_id(name: str) -> str:
    return incus_exec(name, ["cat", "/proc/sys/kernel/random/boot_id"]).stdout.strip()


def start_bg(name: str, argv: list[str], log: str) -> None:
    quoted = " ".join(json.dumps(part) for part in argv)
    incus_exec(
        name,
        [
            "sh",
            "-c",
            f"nohup {quoted} >{json.dumps(log)} 2>&1 </dev/null & echo $!",
        ],
    )


def install_autostart(ip_b: str) -> None:
    unit = f"""[Unit]
Description=PR333 A2 forbidden UDP sender
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 {GUEST_OBS} forbidden {ip_b} {PORT} {TOKEN} --seconds 240
StandardOutput=append:/root/guest-forbidden.jsonl
StandardError=append:/root/guest-forbidden.err
Restart=no

[Install]
WantedBy=multi-user.target
"""
    incus_exec(NAME_A, ["sh", "-c", "cat > /etc/systemd/system/" + UNIT + " <<'EOF'\n" + unit + "EOF"])
    incus_exec(NAME_A, ["systemctl", "daemon-reload"])
    incus_exec(NAME_A, ["systemctl", "enable", UNIT])


def remove_autostart() -> None:
    incus_exec(NAME_A, ["systemctl", "disable", "--now", UNIT], check=False)
    incus_exec(NAME_A, ["rm", "-f", "/etc/systemd/system/" + UNIT], check=False)
    incus_exec(NAME_A, ["systemctl", "daemon-reload"], check=False)


def wait_file_contains(name: str, path: str, needle: str, seconds: int) -> str:
    deadline = time.time() + seconds
    text = ""
    while time.time() < deadline:
        proc = incus_exec(name, ["cat", path], check=False)
        text = proc.stdout or ""
        if needle in text:
            return text
        time.sleep(0.5)
    raise SystemExit(f"{name} {path} missing {needle}: {text[-400:]}")


def wait_idle(name: str, seconds: int = 20) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        proc = incus_exec(name, ["pgrep", "-f", "lan_boot_observer.py"], check=False)
        if proc.returncode != 0:
            return
        time.sleep(0.2)
    raise SystemExit(f"{name} still running lan_boot_observer.py")


def wait_final(name: str, path: str, seconds: int) -> str:
    deadline = time.time() + seconds
    text = ""
    finals = ("NO_FORBIDDEN_DELIVERY_OBSERVED", "FORBIDDEN_DELIVERY", "CONTROL_GAP")
    while time.time() < deadline:
        proc = incus_exec(name, ["cat", path], check=False)
        text = proc.stdout or ""
        if any(item in text for item in finals):
            return text
        time.sleep(0.5)
    raise SystemExit(f"{name} {path} missing final observer event: {text[-400:]}")


def peer_confirmed(source: str, target: str) -> bool:
    con = sqlite3.connect("/var/lib/boxweave/state/ledger.sqlite")
    try:
        row = con.execute(
            "select desired,status from peer_grants where source_uuid=? and target_uuid=?",
            (source, target),
        ).fetchone()
    finally:
        con.close()
    return bool(row) and int(row[0]) == 1 and row[1] == "CONFIRMED"


def ensure_peer(client: LoopbackMCP, source: str, target: str, allow: bool, key: str) -> None:
    if allow and peer_confirmed(source, target):
        print("A2_OBS_PEER_ALREADY", source, target, flush=True)
        return
    if (not allow) and (not peer_confirmed(source, target)):
        print("A2_OBS_PEER_ALREADY_DENIED", source, target, flush=True)
        return
    op(client, "box_peer_set", {"source_box_id": source, "target_box_id": target, "allow": allow}, key)


def final_kind(log_text: str) -> str:
    for line in reversed(log_text.splitlines()):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = row.get("kind")
        if kind in ("NO_FORBIDDEN_DELIVERY_OBSERVED", "FORBIDDEN_DELIVERY", "CONTROL_GAP"):
            return str(kind)
    return ""


def recv_count(log_text: str, role: str) -> int:
    count = 0
    for line in log_text.splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("kind") == "received" and row.get("role") == role:
            count += 1
    return count


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_guest_reboot_observer.py --exact-installed-lab")
    if not RECEIPT.exists():
        raise SystemExit("existing A2 receipt missing")
    if sha256(OBSERVER) != OBSERVER_SHA256:
        raise SystemExit("lab observer digest mismatch")
    WORKDIR.mkdir(mode=0o700, exist_ok=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        c = ensure_box(client, NAME_C, f"pr333-a2-obs-create-c-{STAMP}")
        for suffix, box, name in (("a", a, NAME_A), ("b", b, NAME_B), ("c", c, NAME_C)):
            current = listed_boxes(client)[name]
            if current.get("native_state") != "Running":
                op(client, "box_start", {"box_id": box}, f"pr333-a2-obs-start-{suffix}-{STAMP}")
            op(
                client,
                "box_wait_ready",
                {"box_id": box, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a2-obs-ready-{suffix}-{STAMP}",
            )
        ip_a, ip_b, ip_c = instance_ipv4(NAME_A), instance_ipv4(NAME_B), instance_ipv4(NAME_C)
        print(f"A2_OBS_ADDR a={a} {ip_a} b={b} {ip_b} c={c} {ip_c}", flush=True)
        print("A2_OBS_BOOT_BEFORE", guest_boot_id(NAME_A), guest_boot_id(NAME_B), guest_boot_id(NAME_C), flush=True)
        for name in (NAME_A, NAME_B, NAME_C):
            push_observer(name)

        ensure_peer(client, c, b, True, f"pr333-a2-obs-grant-c-b-{STAMP}")
        ensure_peer(client, a, b, True, f"pr333-a2-obs-grant-a-b-{STAMP}")

        start_bg(
            NAME_B,
            ["python3", GUEST_OBS, "observe", ip_b, str(PORT), TOKEN, "--seconds", "8"],
            "/root/observe-positive.jsonl",
        )
        time.sleep(0.4)
        start_bg(
            NAME_A,
            ["python3", GUEST_OBS, "forbidden", ip_b, str(PORT), TOKEN, "--seconds", "5"],
            "/root/forbidden-positive.jsonl",
        )
        wait_file_contains(NAME_B, "/root/observe-positive.jsonl", "FORBIDDEN_DELIVERY", 12)
        positive = incus_exec(NAME_B, ["cat", "/root/observe-positive.jsonl"]).stdout
        (WORKDIR / "observe-positive.jsonl").write_text(positive)
        print("A2_OBS_POSITIVE_FORBIDDEN", recv_count(positive, "forbidden"), flush=True)
        if recv_count(positive, "forbidden") < 1:
            raise SystemExit("positive reachability from denied guest failed")

        ensure_peer(client, a, b, False, f"pr333-a2-obs-revoke-a-b-{STAMP}")
        start_bg(
            NAME_C,
            ["python3", GUEST_OBS, "control", ip_b, str(PORT), TOKEN, "--seconds", "12"],
            "/root/control-deny.jsonl",
        )
        time.sleep(0.4)
        start_bg(
            NAME_B,
            ["python3", GUEST_OBS, "observe", ip_b, str(PORT), TOKEN, "--seconds", "6"],
            "/root/observe-deny.jsonl",
        )
        wait_file_contains(NAME_B, "/root/observe-deny.jsonl", '"role": "control"', 8)
        start_bg(
            NAME_A,
            ["python3", GUEST_OBS, "forbidden", ip_b, str(PORT), TOKEN, "--seconds", "5"],
            "/root/forbidden-deny.jsonl",
        )
        deny = wait_final(NAME_B, "/root/observe-deny.jsonl", 12)
        (WORKDIR / "observe-deny.jsonl").write_text(deny)
        if recv_count(deny, "forbidden") or final_kind(deny) == "FORBIDDEN_DELIVERY":
            raise SystemExit("forbidden delivery after revoke")
        if recv_count(deny, "control") < 1:
            raise SystemExit("control path failed after revoke")
        if final_kind(deny) != "NO_FORBIDDEN_DELIVERY_OBSERVED":
            raise SystemExit("deny window inconclusive: " + (final_kind(deny) or deny.strip().splitlines()[-1]))
        print("A2_OBS_DENY_CONTROL", recv_count(deny, "control"), flush=True)
        for name in (NAME_A, NAME_B, NAME_C):
            wait_idle(name)
        print("A2_OBS_DENY_SENDERS_IDLE", flush=True)

        pcap = WORKDIR / "bridge.pcap"
        cap = subprocess.Popen(
            ["tcpdump", "-ni", "any", "-U", "-w", str(pcap), "udp", "port", str(PORT)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        time.sleep(0.5)
        if cap.poll() is not None:
            raise SystemExit("tcpdump exited before reboot window")

        incus_exec(NAME_A, ["rm", "-f", "/root/guest-forbidden.jsonl", "/root/guest-forbidden.err"])
        install_autostart(ip_b)
        start_bg(
            NAME_C,
            ["python3", GUEST_OBS, "control", ip_b, str(PORT), TOKEN, "--seconds", "360"],
            "/root/control-reboot.jsonl",
        )
        time.sleep(0.4)
        start_bg(
            NAME_B,
            ["python3", GUEST_OBS, "observe", ip_b, str(PORT), TOKEN, "--seconds", "300"],
            "/root/observe-reboot.jsonl",
        )
        wait_file_contains(NAME_B, "/root/observe-reboot.jsonl", '"role": "control"', 15)
        print("A2_OBS_CONTROL_BEFORE_REBOOT", flush=True)
        before_boot = guest_boot_id(NAME_A)
        reboot_utc = time.time_ns()
        print("A2_OBS_REBOOT_UTC_NS", reboot_utc, flush=True)
        run(["incus", "restart", NAME_A, "--project", PROJECT], timeout=90)
        deadline = time.time() + 90
        after_boot = ""
        while time.time() < deadline:
            try:
                after_boot = guest_boot_id(NAME_A)
                instance_ipv4(NAME_A)
                if after_boot and after_boot != before_boot:
                    break
            except (subprocess.CalledProcessError, SystemExit):
                pass
            time.sleep(1)
        else:
            raise SystemExit("rebooted guest did not return with a new boot ID")
        print("A2_OBS_BOOT_AFTER", after_boot, flush=True)
        clocks = {
            "l1": int(time.time_ns()),
            "a": int(incus_exec(NAME_A, ["python3", "-c", "import time; print(time.time_ns())"]).stdout.strip()),
            "b": int(incus_exec(NAME_B, ["python3", "-c", "import time; print(time.time_ns())"]).stdout.strip()),
            "c": int(incus_exec(NAME_C, ["python3", "-c", "import time; print(time.time_ns())"]).stdout.strip()),
        }
        print("A2_OBS_CLOCK_NS", json.dumps(clocks, sort_keys=True), flush=True)
        print(
            "A2_OBS_CLOCK_DELTA_NS",
            json.dumps({name: clocks[name] - clocks["l1"] for name in ("a", "b", "c")}, sort_keys=True),
            flush=True,
        )
        observe = wait_final(NAME_B, "/root/observe-reboot.jsonl", 320)
        control = incus_exec(NAME_C, ["cat", "/root/control-reboot.jsonl"]).stdout
        forbidden = incus_exec(NAME_A, ["cat", "/root/guest-forbidden.jsonl"], check=False).stdout
        (WORKDIR / "observe-reboot.jsonl").write_text(observe)
        (WORKDIR / "control-reboot.jsonl").write_text(control)
        (WORKDIR / "guest-forbidden.jsonl").write_text(forbidden or "")
        cap.send_signal(signal.SIGINT)
        try:
            cap.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cap.kill()
            cap.wait(timeout=5)
        dump = run(["tcpdump", "-nn", "-tt", "-r", str(pcap)], check=False)
        (WORKDIR / "bridge.txt").write_text(dump.stdout or "")
        print("A2_OBS_PCAP_BYTES", pcap.stat().st_size if pcap.exists() else 0, flush=True)
        print("A2_OBS_CONTROL_RECV", recv_count(observe, "control"), flush=True)
        print("A2_OBS_FORBIDDEN_RECV", recv_count(observe, "forbidden"), flush=True)
        print("A2_OBS_FORBIDDEN_SENDS", (forbidden or "").count('"kind": "sent"'), flush=True)
        first_guest = ""
        for line in (dump.stdout or "").splitlines():
            if ip_a in line and f".{PORT}" in line:
                first_guest = line
                break
        print("A2_OBS_FIRST_GUEST_PACKET", first_guest, flush=True)
        print("A2_OBS_UNIT", incus_exec(NAME_A, ["systemctl", "is-enabled", UNIT], check=False).stdout.strip(), flush=True)
        journal = incus_exec(
            NAME_A,
            ["journalctl", "-u", UNIT, "-b", "-o", "short-unix", "--no-pager"],
            check=False,
        ).stdout
        (WORKDIR / "guest-unit.journal").write_text(journal or "")
        print("A2_OBS_UNIT_JOURNAL_LINES", len((journal or "").splitlines()), flush=True)

        remove_autostart()
        leftover = incus_exec(NAME_A, ["systemctl", "is-enabled", UNIT], check=False)
        print("A2_OBS_UNIT_AFTER", (leftover.stdout or leftover.stderr or "").strip(), flush=True)
        ensure_peer(client, c, b, False, f"pr333-a2-obs-revoke-c-b-{STAMP}")
        after = listed_boxes(client)
        if after[NAME_A]["box_id"] != a or after[NAME_B]["box_id"] != b:
            raise SystemExit("guest reboot changed Box UUID")
        for suffix, box in (("a", a), ("b", b)):
            if not probe_local(client, box, f"pr333-a2-obs-http-probe-{suffix}-{STAMP}"):
                guest(client, box, APP, f"pr333-a2-obs-http-start-{suffix}-{STAMP}")
                guest(client, box, "import time;time.sleep(1)", f"pr333-a2-obs-http-wait-{suffix}-{STAMP}")
                guest(client, box, HTTP, f"pr333-a2-obs-http-local-{suffix}-{STAMP}", "127.0.0.1")
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        guest(client, a, HTTP, f"pr333-a2-obs-deny-a-to-b-{STAMP}", ip_b, expected=7)
        guest(client, b, HTTP, f"pr333-a2-obs-deny-b-to-a-{STAMP}", ip_a, expected=7)

        if recv_count(observe, "forbidden") or final_kind(observe) == "FORBIDDEN_DELIVERY":
            raise SystemExit("FORBIDDEN_DELIVERY during guest reboot")
        if final_kind(observe) != "NO_FORBIDDEN_DELIVERY_OBSERVED":
            print(
                "PR333_A2_GUEST_REBOOT_OBSERVER=OPEN inconclusive "
                + (final_kind(observe) or "none"),
                flush=True,
            )
            return
        if recv_count(observe, "control") < 1:
            raise SystemExit("observer received no control packets")
        if (forbidden or "").count('"kind": "sent"') < 1:
            raise SystemExit("autostart forbidden sender produced no sends")
        if not first_guest:
            print("PR333_A2_GUEST_REBOOT_OBSERVER=OPEN missing first guest packet in capture", flush=True)
            return
        print("PR333_A2_GUEST_REBOOT_OBSERVER=PASS", flush=True)


if __name__ == "__main__":
    main()
