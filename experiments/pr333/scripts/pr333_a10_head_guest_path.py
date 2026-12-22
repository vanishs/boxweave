#!/usr/bin/env python3
"""PR #333 A10 HEAD L2 guest path with a separate public WAN observation.

Runs on a nested installed scoped-lan-v1 controller. Creates two ordinary
L2 guests, then checks identity, default peer denial, one directional
grant/revoke, stop/start NIC churn and post-churn denial. Records public
WAN separately. A public WAN timeout does not convert lifecycle PASS.
Does not install a controller inside L2. Does not print tokens.
"""
from __future__ import annotations

import base64
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a10.receipt")
NAME_A = "pr333-a10-g1"
NAME_B = "pr333-a10-g2"
STAMP = "20261221d"
PROJECT = "user-1001"
IMAGE = "boxweave-ubuntu-24.04"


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


def box_id(box: dict) -> str:
    return box.get("box_uuid") or box.get("box_id")


def native_ipv4(name: str) -> str:
    out = subprocess.check_output(
        ["incus", "--project", PROJECT, "list", name, "--format", "csv", "-c", "4"],
        text=True,
    ).strip()
    token = out.split()[0] if out else ""
    if not token or ":" in token:
        raise SystemExit(f"no native ipv4 for {name}: {out!r}")
    return token


def guest(client: LoopbackMCP, box: str, argv: list[str], key: str) -> dict:
    done = op(
        client,
        "box_exec",
        {"box_id": box, "argv": argv, "timeout_ms": 90000},
        key,
    )
    out = client.operation_output(done["operation_id"])
    err = client.operation_output(done["operation_id"], stream="stderr")

    def decode(chunk: dict) -> str:
        if chunk.get("text"):
            return chunk["text"]
        if chunk.get("content_base64"):
            return base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
        return ""

    stdout = decode(out)
    stderr = decode(err)
    exit_code = out.get("exit_code")
    print("GUEST_EXIT", key, exit_code, flush=True)
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    return {"exit_code": exit_code, "stdout": stdout, "stderr": stderr, "operation_id": done["operation_id"]}


def ensure_guest(client: LoopbackMCP, name: str, suffix: str) -> str:
    boxes = listed_boxes(client)
    if name in boxes:
        box = boxes[name]
        ident = box_id(box)
        print("A10_REUSE", name, ident, box.get("native_state"), flush=True)
        if box.get("native_state") != "Running":
            op(client, "box_start", {"box_id": ident}, f"pr333-a10-start-{suffix}-{STAMP}")
    else:
        created = op(
            client,
            "box_create",
            {
                "name": name,
                "cpu": 1,
                "memory_mib": 1024,
                "disk_gib": 8,
                "image": IMAGE,
                "internet": True,
                "start": True,
            },
            f"pr333-a10-create-{suffix}-{STAMP}",
        )
        ident = created.get("box_uuid") or created.get("box_id")
        print("A10_CREATE", name, ident, flush=True)
    op(
        client,
        "box_wait_ready",
        {"box_id": ident, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a10-ready-{suffix}-{STAMP}",
    )
    return ident


def ensure_ping(client: LoopbackMCP, box: str, suffix: str) -> None:
    probe = guest(
        client,
        box,
        ["bash", "-lc", "command -v ping >/dev/null && command -v curl >/dev/null"],
        f"pr333-a10-tools-probe-{suffix}-{STAMP}",
    )
    if probe["exit_code"] == 0:
        return
    install = guest(
        client,
        box,
        [
            "bash",
            "-lc",
            "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends iputils-ping curl >/dev/null",
        ],
        f"pr333-a10-tools-install-{suffix}-{STAMP}",
    )
    if install["exit_code"] != 0:
        raise SystemExit(f"tool install failed on {suffix}")


def deny_peers(client: LoopbackMCP, src: str, ip_a: str, ip_b: str, key: str) -> None:
    iso = guest(
        client,
        src,
        [
            "bash",
            "-lc",
            f"ping -c 2 -W 2 {ip_a}; echo PEER_A_RC=$?; ping -c 2 -W 2 {ip_b}; echo PEER_B_RC=$?",
        ],
        key,
    )
    if "PEER_A_RC=0" in iso["stdout"] or "PEER_B_RC=0" in iso["stdout"]:
        raise SystemExit(f"peer packet succeeded without grant: {key}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a10_head_guest_path.py --exact-installed-lab")
    if not RECEIPT.exists():
        raise SystemExit("A10 receipt missing")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        if not client.host_status().get("ready"):
            raise SystemExit("controller not ready")
        a = ensure_guest(client, NAME_A, "g1")
        b = ensure_guest(client, NAME_B, "g2")
        if a == b:
            raise SystemExit("duplicate guest uuid")
        ensure_ping(client, a, "g1")
        ensure_ping(client, b, "g2")
        ident = guest(
            client,
            a,
            ["bash", "-lc", "hostname; id; ip -4 -br addr; ip -4 route"],
            f"pr333-a10-ident-g1-{STAMP}",
        )
        if ident["exit_code"] != 0:
            raise SystemExit("guest identity exec failed")
        wan = guest(
            client,
            a,
            ["bash", "-lc", "curl -4 -fsSI --connect-timeout 5 --max-time 15 https://example.com | head -5; echo WAN_RC=$?"],
            f"pr333-a10-wan-g1-{STAMP}",
        )
        print(f"A10_PUBLIC_WAN_EXIT {wan['exit_code']}", flush=True)
        ip_a, ip_b = native_ipv4(NAME_A), native_ipv4(NAME_B)
        print("A10_ADDR", NAME_A, a, ip_a, NAME_B, b, ip_b, flush=True)
        deny_peers(client, a, ip_b, ip_b, f"pr333-a10-peer-deny-g1-{STAMP}")
        deny_peers(client, b, ip_a, ip_a, f"pr333-a10-peer-deny-g2-{STAMP}")
        op(
            client,
            "box_peer_set",
            {"source_box_id": a, "target_box_id": b, "allow": True},
            f"pr333-a10-grant-g1-g2-{STAMP}",
        )
        allow = guest(
            client,
            a,
            ["bash", "-lc", f"ping -c 2 -W 2 {ip_b}; echo GRANT_RC=$?"],
            f"pr333-a10-grant-ping-{STAMP}",
        )
        if "GRANT_RC=0" not in allow["stdout"]:
            raise SystemExit("granted direction did not pass packets")
        reverse = guest(
            client,
            b,
            ["bash", "-lc", f"ping -c 2 -W 2 {ip_a}; echo REVERSE_RC=$?"],
            f"pr333-a10-reverse-deny-{STAMP}",
        )
        if "REVERSE_RC=0" in reverse["stdout"]:
            raise SystemExit("ungranted reverse direction passed packets")
        op(
            client,
            "box_peer_set",
            {"source_box_id": a, "target_box_id": b, "allow": False},
            f"pr333-a10-revoke-g1-g2-{STAMP}",
        )
        deny_peers(client, a, ip_b, ip_b, f"pr333-a10-post-revoke-{STAMP}")
        before = client.call("box_get", {"box_id": a}).structured["box"]
        op(client, "box_stop", {"box_id": a}, f"pr333-a10-stop-g1-{STAMP}")
        op(client, "box_start", {"box_id": a}, f"pr333-a10-start-churn-g1-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-ready-churn-g1-{STAMP}",
        )
        after = client.call("box_get", {"box_id": a}).structured["box"]
        print("A10_UUID_BEFORE", before.get("box_id"), "AFTER", after.get("box_id"), flush=True)
        if before.get("box_id") != after.get("box_id"):
            raise SystemExit("guest UUID changed across NIC churn")
        churn = guest(
            client,
            a,
            ["bash", "-lc", "hostname; ip -4 -br addr"],
            f"pr333-a10-post-churn-g1-{STAMP}",
        )
        if churn["exit_code"] != 0:
            raise SystemExit("post-churn exec failed")
        ip_a2, ip_b2 = native_ipv4(NAME_A), native_ipv4(NAME_B)
        print("A10_ADDR_CHURN", ip_a2, ip_b2, flush=True)
        deny_peers(client, a, ip_b2, ip_b2, f"pr333-a10-peer-deny-churn-{STAMP}")
        print("PR333_A10_HEAD_GUEST_PATH=PASS", flush=True)


if __name__ == "__main__":
    main()
