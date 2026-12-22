#!/usr/bin/env python3
"""PR #333 A2 isolation after nested guest reboot.

Reboots the retained A2 pair inside the packet lab. Does not reboot the
outer lab or restart the controller. Requires the same UUIDs, local HTTP
responders, and denied peer traffic in both directions after reboot.
"""
from __future__ import annotations

import os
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
    guest,
    instance_ipv4,
    listed_boxes,
    nic_acl,
    probe_local,
)

STAMP = "20261221a"


def reboot(name: str) -> None:
    subprocess.check_call(["incus", "restart", name, "--project", PROJECT])


def wait_running(name: str) -> None:
    deadline = time.time() + 90
    while time.time() < deadline:
        raw = subprocess.check_output(
            ["incus", "info", name, "--project", PROJECT],
            text=True,
        )
        if "Status: RUNNING" in raw or "Status: Running" in raw:
            try:
                instance_ipv4(name)
                return
            except SystemExit:
                pass
        time.sleep(1)
    raise SystemExit(f"{name} did not return Running with IPv4 after reboot")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a2_guest_reboot.py --exact-installed-lab")
    if not Path("/usr/local/bin/boxweave").is_file():
        raise SystemExit("installed controller missing")
    if not RECEIPT.exists():
        raise SystemExit("existing A2 receipt missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print(f"A2_BEFORE a={a} b={b}", flush=True)
        reboot(NAME_A)
        reboot(NAME_B)
        wait_running(NAME_A)
        wait_running(NAME_B)
        after = listed_boxes(client)
        if after[NAME_A]["box_id"] != a or after[NAME_B]["box_id"] != b:
            raise SystemExit("guest reboot changed Box UUID")
        for suffix, box in (("a", a), ("b", b)):
            if not probe_local(client, box, f"pr333-a2-reboot-http-probe-{suffix}-{STAMP}"):
                guest(client, box, APP, f"pr333-a2-reboot-http-start-{suffix}-{STAMP}")
                guest(client, box, "import time;time.sleep(1)", f"pr333-a2-reboot-http-wait-{suffix}-{STAMP}")
                guest(client, box, HTTP, f"pr333-a2-reboot-http-local-{suffix}-{STAMP}", "127.0.0.1")
        ip_a, ip_b = instance_ipv4(NAME_A), instance_ipv4(NAME_B)
        print(f"A2_ADDR a={a} {ip_a} b={b} {ip_b}", flush=True)
        nic_acl(NAME_A)
        nic_acl(NAME_B)
        print("A2_BRIDGE_PORTS", flush=True)
        subprocess.run(["bridge", "link"], check=False)
        guest(client, a, HTTP, f"pr333-a2-reboot-deny-a-to-b-{STAMP}", ip_b, expected=7)
        guest(client, b, HTTP, f"pr333-a2-reboot-deny-b-to-a-{STAMP}", ip_a, expected=7)
        guest(client, a, HTTP, f"pr333-a2-reboot-local-a-{STAMP}", "127.0.0.1")
        guest(client, b, HTTP, f"pr333-a2-reboot-local-b-{STAMP}", "127.0.0.1")
        print("PR333_A2_GUEST_REBOOT=PASS", flush=True)


if __name__ == "__main__":
    main()
