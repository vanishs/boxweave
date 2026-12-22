#!/usr/bin/env python3
"""PR #333 remaining A7 cases on one exact installed lab.

Each invocation runs one named case. Drift is injected only to prove
refusal, then the original receipt, table witness or uplink identity is
restored. Does not print tokens. Does not reboot the lab.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")
CASES = (
    "service-restart",
    "lost-receipt",
    "changed-handle",
    "replaced-exit",
    "interrupt-activation",
)


def run(argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, check=check, text=True, capture_output=True)


def sh(cmd: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["sh", "-c", cmd], check=check, text=True, capture_output=True)


def digest() -> str:
    return json.loads(RECORD.read_text())["Digest"]


def receipt_path() -> Path:
    return Path("/run/boxweave-lan-" + digest())


def table_name() -> str:
    out = run(["nft", "list", "tables"]).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "table" and parts[1] == "inet" and parts[2].startswith("bw_lan_"):
            return parts[2]
    raise SystemExit("LAN table missing")


def table_handle(name: str) -> int:
    env = json.loads(run(["nft", "-j", "-a", "list", "tables", "inet"]).stdout)
    handle = 0
    for obj in env.get("nftables", [])[1:]:
        table = obj.get("table") or {}
        if table.get("name") == name:
            if handle:
                raise SystemExit("ambiguous LAN table handle")
            handle = int(table["handle"])
    if not handle:
        raise SystemExit("missing LAN table handle")
    return handle


def doctor_text() -> str:
    proc = run(
        ["/usr/local/bin/boxweave", "doctor", "--summary", "-project", "user-1001"],
        check=False,
    )
    return (proc.stdout or "") + (proc.stderr or "")


def doctor_unverified() -> bool:
    return "LAN_BOUNDARY_UNVERIFIED" in doctor_text()


def doctor_healthy() -> bool:
    text = doctor_text()
    return "LAN_BOUNDARY_UNVERIFIED" not in text and "HEALTHY_OBSERVED" in text


def units() -> str:
    return run(
        ["systemctl", "is-active", "boxweave-scoped-guard.service", "incus.service", "boxweave.service", "boxweave-scoped-lifecycle.service"],
        check=False,
    ).stdout


def restore_receipt(backup: Path, dest: Path) -> None:
    dest.write_bytes(backup.read_bytes())
    os.chmod(dest, 0o600)


def wait_healthy(seconds: int = 40) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if doctor_healthy() and "active" in units():
            return
        time.sleep(1)
    raise SystemExit("lab did not return to healthy LAN state")


def ping_peer(peer: str) -> None:
    subprocess.Popen(
        ["ping", "-c", "8", "-W", "1", peer],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def case_service_restart(peer: str) -> None:
    print("A7R_BEFORE", units().replace("\n", " "), flush=True)
    before_handle = table_handle(table_name())
    before_receipt = receipt_path().read_bytes()
    ping_peer(peer)
    for unit in (
        "boxweave-scoped-guard.service",
        "incus.service",
        "boxweave.service",
        "boxweave-scoped-lifecycle.service",
    ):
        proc = run(["systemctl", "restart", unit], check=False)
        print("A7R_RESTART", unit, proc.returncode, (proc.stderr or "").strip(), flush=True)
        if proc.returncode != 0:
            raise SystemExit("service restart failed: " + unit)
        time.sleep(1)
        if "bw_lan_" not in run(["nft", "list", "tables"]).stdout:
            raise SystemExit("LAN table disappeared during " + unit)
    wait_healthy()
    after_handle = table_handle(table_name())
    print("A7R_HANDLE_BEFORE", before_handle, "AFTER", after_handle, flush=True)
    if receipt_path().read_bytes() != before_receipt and after_handle == before_handle:
        raise SystemExit("receipt changed without table handle change")
    if not doctor_healthy():
        raise SystemExit("doctor not healthy after service restart")
    print("PR333_A7_SERVICE_RESTART=PASS", flush=True)


def case_lost_receipt(peer: str) -> None:
    path = receipt_path()
    backup = Path("/tmp/pr333-a7-receipt.bak")
    shutil.copy2(path, backup)
    original = path.read_bytes()
    ping_peer(peer)
    path.unlink()
    print("A7R_RECEIPT_REMOVED", path, flush=True)
    unverified = doctor_unverified()
    print("A7R_DOCTOR_UNVERIFIED", unverified, flush=True)
    restart = run(["systemctl", "restart", "boxweave-scoped-guard.service"], check=False)
    print("A7R_GUARD_RESTART_RC", restart.returncode, (restart.stderr or "").strip()[-400:], flush=True)
    refused = unverified and restart.returncode != 0
    restore_receipt(backup, path)
    run(["systemctl", "restart", "boxweave-scoped-guard.service"], check=False)
    run(["systemctl", "restart", "boxweave-scoped-lifecycle.service"], check=False)
    wait_healthy()
    if path.read_bytes() != original:
        raise SystemExit("receipt restore mismatch")
    if not refused:
        raise SystemExit("lost receipt did not refuse")
    print("PR333_A7_LOST_RECEIPT=PASS", flush=True)


def case_changed_handle(peer: str) -> None:
    name = table_name()
    before = table_handle(name)
    dump = run(["nft", "list", "table", "inet", name]).stdout
    backup = Path("/tmp/pr333-a7-handle-receipt.bak")
    shutil.copy2(receipt_path(), backup)
    ping_peer(peer)
    run(["nft", "delete", "table", "inet", name])
    # Recreate from the saved dump so rules stay identical while the handle changes.
    proc = subprocess.run(["nft", "-f", "-"], input=dump, text=True, capture_output=True)
    if proc.returncode != 0:
        restore_receipt(backup, receipt_path())
        raise SystemExit("failed to recreate LAN table: " + (proc.stderr or ""))
    after = table_handle(name)
    print("A7R_HANDLE_BEFORE", before, "AFTER", after, flush=True)
    unverified = doctor_unverified()
    print("A7R_DOCTOR_UNVERIFIED", unverified, flush=True)
    restart = run(["systemctl", "restart", "boxweave-scoped-guard.service"], check=False)
    print("A7R_GUARD_RESTART_RC", restart.returncode, (restart.stderr or "").strip()[-400:], flush=True)
    refused = after != before and unverified and restart.returncode != 0
    original = backup.read_bytes().decode()
    _old_handle, guard_digest = original.split(" ", 1)
    receipt_path().write_text(f"{after} {guard_digest}")
    os.chmod(receipt_path(), 0o600)
    run(["systemctl", "restart", "boxweave-scoped-guard.service"], check=False)
    run(["systemctl", "restart", "boxweave-scoped-lifecycle.service"], check=False)
    if not refused:
        raise SystemExit("changed table handle did not refuse")
    wait_healthy()
    print("PR333_A7_CHANGED_HANDLE=PASS", flush=True)


def case_replaced_exit(peer: str) -> None:
    uplink = "eth0"
    before_idx = Path("/sys/class/net/eth0/ifindex").read_text().strip()
    before_mac = Path("/sys/class/net/eth0/address").read_text().strip()
    addr4 = run(["ip", "-4", "-o", "addr", "show", "dev", "eth0"]).stdout
    addr6 = run(["ip", "-6", "-o", "addr", "show", "dev", "eth0", "scope", "global"], check=False).stdout
    ping_peer(peer)
    run(["ip", "link", "set", "eth0", "down"])
    run(["ip", "link", "set", "eth0", "name", "eth0save"])
    run(["ip", "link", "add", "eth0", "type", "dummy"])
    run(["ip", "link", "set", "eth0", "up"])
    after_idx = Path("/sys/class/net/eth0/ifindex").read_text().strip()
    after_mac = Path("/sys/class/net/eth0/address").read_text().strip()
    print("A7R_EXIT_BEFORE", before_idx, before_mac, flush=True)
    print("A7R_EXIT_AFTER", after_idx, after_mac, flush=True)
    unverified = doctor_unverified()
    print("A7R_DOCTOR_UNVERIFIED", unverified, flush=True)
    restart = run(["systemctl", "restart", "boxweave-scoped-guard.service"], check=False)
    print("A7R_GUARD_RESTART_RC", restart.returncode, (restart.stderr or "").strip()[-400:], flush=True)
    refused = after_idx != before_idx and unverified
    run(["ip", "link", "del", "eth0"], check=False)
    run(["ip", "link", "set", "eth0save", "name", "eth0"])
    run(["ip", "link", "set", "eth0", "up"])
    # Address and default route may drop with the rename; restore IPv4.
    if "inet " in addr4:
        cidr = addr4.split()[3]
        run(["ip", "addr", "replace", cidr, "dev", "eth0"], check=False)
    for line in addr6.splitlines():
        parts = line.split()
        if "inet6" in parts:
            run(["ip", "addr", "replace", parts[parts.index("inet6") + 1], "dev", "eth0"], check=False)
    run(["ip", "route", "replace", "default", "via", "10.249.1.1", "dev", "eth0"], check=False)
    run(["systemctl", "restart", "boxweave-scoped-guard.service"], check=False)
    run(["systemctl", "restart", "boxweave-scoped-lifecycle.service"], check=False)
    wait_healthy()
    restored_mac = Path("/sys/class/net/eth0/address").read_text().strip()
    if restored_mac != before_mac:
        raise SystemExit("uplink MAC not restored")
    if not refused:
        raise SystemExit("replaced exit did not refuse")
    print("PR333_A7_REPLACED_EXIT=PASS", flush=True)


def case_interrupt_activation(peer: str) -> None:
    ping_peer(peer)
    before_tables = run(["nft", "list", "tables"]).stdout
    stop = run(["systemctl", "stop", "boxweave-scoped-lifecycle.service"], check=False)
    print("A7R_LIFECYCLE_STOP", stop.returncode, flush=True)
    start = subprocess.Popen(
        ["systemctl", "start", "boxweave-scoped-lifecycle.service"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.2)
    killed = run(["pkill", "-f", "boxweave native-scoped-lifecycle-serve"], check=False)
    print("A7R_LIFECYCLE_KILL", killed.returncode, flush=True)
    try:
        start.wait(timeout=10)
    except subprocess.TimeoutExpired:
        start.kill()
    time.sleep(1)
    mid_tables = run(["nft", "list", "tables"]).stdout
    print("A7R_TABLES_BEFORE\n", before_tables, flush=True)
    print("A7R_TABLES_MID\n", mid_tables, flush=True)
    if "bw_lan_" not in mid_tables:
        run(["systemctl", "start", "boxweave-scoped-guard.service"], check=False)
        run(["systemctl", "start", "boxweave-scoped-lifecycle.service"], check=False)
        raise SystemExit("LAN table disappeared during interrupted activation")
    run(["systemctl", "start", "boxweave-scoped-guard.service"], check=False)
    run(["systemctl", "start", "boxweave-scoped-lifecycle.service"], check=False)
    wait_healthy()
    if not doctor_healthy():
        raise SystemExit("doctor not healthy after interrupted activation resume")
    print("PR333_A7_INTERRUPT_ACTIVATION=PASS", flush=True)


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 4 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a7_remaining.py --exact-installed-lab CASE PEER_IPV4")
    case, peer = sys.argv[2], sys.argv[3]
    if case not in CASES:
        raise SystemExit("unknown A7 case")
    if not RECORD.is_file():
        raise SystemExit("LAN record missing")
    print("A7R_BUILD", run(["/usr/local/bin/boxweave", "build-info"]).stdout.strip(), flush=True)
    print("A7R_DIGEST", digest(), flush=True)
    print("A7R_CASE", case, "PEER", peer, flush=True)
    print("A7R_RECEIPT", receipt_path(), hashlib.sha256(receipt_path().read_bytes()).hexdigest(), flush=True)
    {
        "service-restart": case_service_restart,
        "lost-receipt": case_lost_receipt,
        "changed-handle": case_changed_handle,
        "replaced-exit": case_replaced_exit,
        "interrupt-activation": case_interrupt_activation,
    }[case](peer)


if __name__ == "__main__":
    main()
