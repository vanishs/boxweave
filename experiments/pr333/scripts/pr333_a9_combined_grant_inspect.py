#!/usr/bin/env python3
"""Inspect the failed combined Peer grant without mutating dependencies.

Reads the original inner Operation, Box snapshots and Incus NIC ACLs.
Does not revoke, stop, or recreate grants. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
PROJECT = "user-1001"
GRANT_OP = "8e4102b4c7a0a380324246560a999abb"
NAMES = ("pr333-a9m-comb-src", "pr333-a9m-comb-dst", "pr333-a9m-peer-src", "pr333-a9m-peer-dst")


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_combined_grant_inspect.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=False, timeout=60) as client:
        op = client.call("operation_get", {"operation_id": GRANT_OP}).structured
        print("A9M_GRANT_OP", json.dumps(op, sort_keys=True, default=str), flush=True)
        boxes = listed_boxes(client)
        for name in NAMES:
            box = boxes.get(name)
            if not box:
                print("A9M_MISSING", name, flush=True)
                continue
            got = client.call("box_get", {"box_id": box["box_id"]}).structured
            print("A9M_BOX", name, json.dumps(got, sort_keys=True, default=str), flush=True)
            raw = subprocess.check_output(
                ["incus", "config", "show", name, "--project", PROJECT, "--expanded"],
                text=True,
            )
            acl = ""
            for line in raw.splitlines():
                if line.strip().startswith("security.acls:"):
                    acl = line.split(":", 1)[1].strip()
                    break
            print("A9M_ACL_NAME", name, acl, flush=True)
            if acl:
                shown = subprocess.check_output(["incus", "network", "acl", "show", acl], text=True)
                print("A9M_ACL", name, shown, flush=True)
        listed = subprocess.run(
            ["incus", "network", "forward", "list", "incusbr-1001", "--project", PROJECT],
            capture_output=True,
            text=True,
        )
        print("A9M_FORWARDS_RC", listed.returncode, flush=True)
        print(listed.stdout, flush=True)
        print(listed.stderr, flush=True)
    print("PR333_A9_COMBINED_GRANT_INSPECT=RECORDED", flush=True)


if __name__ == "__main__":
    main()
