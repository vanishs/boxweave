#!/usr/bin/env python3
"""Install or remove the A7 forbidden UDP sender as a guest autostart task.

Copies lan_boot_observer.py into the forbidden guest, writes a systemd unit
that starts the sender early, and can remove that unit after evidence.
Does not reboot the lab or print tokens beyond the run identifier argument.
"""
from __future__ import annotations

import os
import subprocess
import sys

PROJECT = "user-1001"
GUEST = "pr333-a7-a"
UNIT = "pr333-a7-forbidden.service"
OBSERVER = "/root/pr333/lan_boot_observer.py"


def incus(*args: str) -> str:
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True)


def install(ip: str, port: str, token: str) -> None:
    if not os.path.isfile(OBSERVER):
        raise SystemExit("lan_boot_observer.py missing")
    subprocess.check_call(
        ["incus", "--project", PROJECT, "file", "push", OBSERVER, f"{GUEST}/root/lan_boot_observer.py"]
    )
    unit = f"""[Unit]
Description=PR333 A7 forbidden UDP sender
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /root/lan_boot_observer.py forbidden {ip} {port} {token} --seconds 240
StandardOutput=append:/root/a7-forbidden.jsonl
StandardError=append:/root/a7-forbidden.jsonl

[Install]
WantedBy=multi-user.target
"""
    subprocess.run(
        ["incus", "--project", PROJECT, "exec", GUEST, "--", "bash", "-lc", "mkdir -p /etc/systemd/system"],
        check=True,
    )
    proc = subprocess.run(
        ["incus", "--project", PROJECT, "exec", GUEST, "--", "bash", "-lc", f"cat > /etc/systemd/system/{UNIT}"],
        input=unit,
        text=True,
        check=True,
    )
    subprocess.check_call(
        [
            "incus",
            "--project",
            PROJECT,
            "exec",
            GUEST,
            "--",
            "bash",
            "-lc",
            f"systemctl daemon-reload && systemctl enable {UNIT} && systemctl restart {UNIT} && systemctl is-enabled {UNIT}",
        ]
    )
    print("A7_GUEST_UNIT", incus("exec", GUEST, "--", "systemctl", "is-enabled", UNIT).strip(), flush=True)
    print("PR333_A7_GUEST_AUTOSTART=INSTALLED", flush=True)


def remove() -> None:
    subprocess.run(
        [
            "incus",
            "--project",
            PROJECT,
            "exec",
            GUEST,
            "--",
            "bash",
            "-lc",
            f"systemctl disable --now {UNIT} || true; rm -f /etc/systemd/system/{UNIT}; systemctl daemon-reload",
        ],
        check=False,
    )
    print("PR333_A7_GUEST_AUTOSTART=REMOVED", flush=True)


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) < 3 or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit("usage: pr333_a7_guest_autostart.py --exact-installed-lab install IP PORT TOKEN | remove")
    if sys.argv[2] == "remove":
        remove()
        return
    if sys.argv[2] != "install" or len(sys.argv) != 6:
        raise SystemExit("usage: pr333_a7_guest_autostart.py --exact-installed-lab install IP PORT TOKEN | remove")
    install(sys.argv[3], sys.argv[4], sys.argv[5])


if __name__ == "__main__":
    main()
