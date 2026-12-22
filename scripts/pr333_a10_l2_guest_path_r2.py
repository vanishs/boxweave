#!/usr/bin/env python3
"""PR #333 A10 L0 controller -> L1 controller -> L2 guest path, retry.

Uses the installed L1 loopback MCP to exercise the existing L2 guest:
identity, exec, WAN, peer isolation, stop/start NIC churn. Peer IPv4 is
read from native L1 inventory when box_list omits addresses. Does not
install a controller inside L2. Does not print tokens.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a3.receipt")
L2_NAME = "pr333-a10-l2"
PEER_A = "pr333-a3-lan"
PEER_B = "pr333-a3-lanb"
STAMP = "20261221c"
PROJECT = "user-1001"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a10")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str) -> dict:
    done = op(
        client,
        "box_exec",
        {"box_id": box_id, "argv": argv, "timeout_ms": 60000},
        key,
    )
    output = client.call(
        "operation_output_get",
        {"operation_id": done["operation_id"], "stream": "both", "format": "text"},
    ).structured
    streams = {item["stream"]: item for item in output.get("streams") or []}
    stdout = (streams.get("stdout") or {}).get("text") or ""
    stderr = (streams.get("stderr") or {}).get("text") or ""
    exit_code = (streams.get("stdout") or {}).get("exit_code")
    print("GUEST_EXIT", key, exit_code, flush=True)
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    return {"exit_code": exit_code, "stdout": stdout, "stderr": stderr, "operation_id": done["operation_id"]}


def box_id(box: dict) -> str:
    return box.get("box_uuid") or box.get("box_id")


def native_ipv4(name: str) -> str:
    out = subprocess.check_output(
        ["incus", "--project", PROJECT, "list", name, "--format", "csv", "-c", "4"],
        text=True,
    ).strip()
    # Example: 10.229.37.37 (eth0)
    token = out.split()[0] if out else ""
    if not token or ":" in token:
        raise SystemExit(f"no native ipv4 for {name}: {out!r}")
    return token


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a10_l2_guest_path_r2.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        for name in (L2_NAME, PEER_A, PEER_B):
            if name not in boxes:
                raise SystemExit(f"missing nested box {name}")
        l2 = boxes[L2_NAME]
        l2_id = box_id(l2)
        print("L2", l2_id, l2.get("native_state"), "nesting", l2.get("nesting"), flush=True)
        op(
            client,
            "box_wait_ready",
            {"box_id": l2_id, "timeout_seconds": 120, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-l2-ready-{STAMP}",
        )
        ident = guest(
            client,
            l2_id,
            ["bash", "-lc", "hostname; id; ip -4 -br addr; ip -4 route; cat /proc/self/attr/current"],
            f"pr333-a10-l2-ident-{STAMP}",
        )
        if ident["exit_code"] != 0:
            raise SystemExit("L2 identity exec failed")
        wan = guest(
            client,
            l2_id,
            ["bash", "-lc", "curl -4 -fsSI --connect-timeout 5 --max-time 15 https://example.com | head -5"],
            f"pr333-a10-l2-wan-{STAMP}",
        )
        if wan["exit_code"] != 0:
            raise SystemExit("L2 WAN failed")
        print("L2_WAN_RC", wan["exit_code"], flush=True)
        peer_a = native_ipv4(PEER_A)
        peer_b = native_ipv4(PEER_B)
        print("PEER_A", peer_a, "PEER_B", peer_b, flush=True)
        iso = guest(
            client,
            l2_id,
            [
                "bash",
                "-lc",
                f"ping -c 2 -W 2 {peer_a}; echo PEER_A_RC=$?; ping -c 2 -W 2 {peer_b}; echo PEER_B_RC=$?",
            ],
            f"pr333-a10-l2-peer-deny-{STAMP}",
        )
        print("L2_PEER_PROBE_RC", iso["exit_code"], flush=True)
        if "PEER_A_RC=0" in iso["stdout"] or "PEER_B_RC=0" in iso["stdout"]:
            raise SystemExit("L2 reached a peer without a grant")
        before = client.call("box_get", {"box_id": l2_id}).structured["box"]
        op(client, "box_stop", {"box_id": l2_id}, f"pr333-a10-l2-stop-{STAMP}")
        op(client, "box_start", {"box_id": l2_id}, f"pr333-a10-l2-start-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": l2_id, "timeout_seconds": 120, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-l2-ready-churn-{STAMP}",
        )
        after = client.call("box_get", {"box_id": l2_id}).structured["box"]
        print("L2_UUID_BEFORE", before.get("box_id"), "AFTER", after.get("box_id"), flush=True)
        if before.get("box_id") != after.get("box_id"):
            raise SystemExit("L2 UUID changed across NIC churn")
        churn = guest(
            client,
            l2_id,
            ["bash", "-lc", "hostname; ip -4 -br addr; curl -4 -fsSI --connect-timeout 5 --max-time 15 https://example.com | head -3"],
            f"pr333-a10-l2-post-churn-{STAMP}",
        )
        if churn["exit_code"] != 0:
            raise SystemExit("L2 post-churn exec/WAN failed")
        iso2 = guest(
            client,
            l2_id,
            [
                "bash",
                "-lc",
                f"ping -c 2 -W 2 {peer_a}; echo PEER_A_RC=$?; ping -c 2 -W 2 {peer_b}; echo PEER_B_RC=$?",
            ],
            f"pr333-a10-l2-peer-deny-churn-{STAMP}",
        )
        if "PEER_A_RC=0" in iso2["stdout"] or "PEER_B_RC=0" in iso2["stdout"]:
            raise SystemExit("L2 reached a peer after NIC churn")
        print("PR333_A10_L2_GUEST_PATH=PASS", flush=True)


if __name__ == "__main__":
    main()
