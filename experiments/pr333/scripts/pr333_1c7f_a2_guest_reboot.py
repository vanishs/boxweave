#!/usr/bin/env python3
"""A2 guest reboot isolation on the 1c7f3774 reuse pair.

Stops and starts pr333-a2r-b, then requires local HTTP and peer denial.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_1c7f_a2_reuse import HTTP, NAME_A, NAME_B, guest, isolate, ipv4, listed, op  # noqa: E402

STAMP = "20261221c7fb"


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a2_guest_reboot.py --exact-installed-lab")
    token = token_from_receipt("/root/pr333/a2.receipt")
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("A2B_A", a, "A2B_B", b, flush=True)
        op(client, "box_stop", {"box_id": b, "timeout_seconds": 60}, f"pr333-a2b-stop-{STAMP}")
        op(client, "box_start", {"box_id": b}, f"pr333-a2b-start-{STAMP}")
        isolate(client, a, b, "reboot")
        print("A2B_IP", ipv4(NAME_A), ipv4(NAME_B), flush=True)
        print("PR333_A2_GUEST_REBOOT=PASS", flush=True)


if __name__ == "__main__":
    main()
