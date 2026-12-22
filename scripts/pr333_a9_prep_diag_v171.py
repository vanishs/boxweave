#!/usr/bin/env python3
"""PR #333 A9 v1.7.1 failed upgrade-plan diagnostics.

Starts named Boxes, optionally recreates diagnostic Peer/Forward claims,
and records the original upgrade plan refusal plus LAN_PREPARATION_REQUIRED
counts. Does not apply conversion or treat recreated claims as preserved
original IDs. CASE is running, peer, forward or combined.
Leaves the named Boxes stopped with autostart off.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

CASES = {
    "running": ("pr333-a9m-control",),
    "peer": ("pr333-a9m-peer-src", "pr333-a9m-peer-dst"),
    "forward": ("pr333-a9m-fwd",),
    "combined": ("pr333-a9m-comb-src", "pr333-a9m-comb-dst"),
}
PORTS = {"forward": 18181, "combined": 18182}
PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a9.receipt")
CAND = Path("/root/pr333/candidate-f045")
CSHA = "352e1484ecf49990d6eb566329079c489b12346c133206bc30be832371ae5749"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
UPLINK = "@default"
LEDGER = Path("/var/lib/boxweave/state/ledger.sqlite")
LISTEN = r"""
import socket,subprocess,sys
port=int(sys.argv[1])
s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
try:
    s.bind(("127.0.0.1",port)); s.close()
except OSError:
    raise SystemExit(0)
subprocess.Popen([sys.executable,"-c",
"import socket,sys\n"
"port=int(sys.argv[1])\n"
"s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
"s.bind(('127.0.0.1',port));s.listen(8)\n"
"while True:\n"
" c,_=s.accept();c.sendall(b'A9D');c.close()",
str(port)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
stderr=subprocess.DEVNULL,start_new_session=True)
"""


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, check=False)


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


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9v")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def inventory() -> dict:
    listed = run(["incus", "list", "--project", PROJECT, "--format", "json"])
    if listed.returncode != 0:
        raise SystemExit(listed.stderr)
    boxes = []
    for item in json.loads(listed.stdout):
        boxes.append(
            {
                "name": item.get("name"),
                "status": item.get("status"),
                "uuid": (item.get("config") or {}).get("volatile.uuid"),
                "autostart": (item.get("config") or {}).get("boot.autostart"),
            }
        )
    return {"boxes": boxes}


def claims() -> dict:
    con = sqlite3.connect(str(LEDGER))
    peers = [
        {"source": r[0], "target": r[1], "status": r[2]}
        for r in con.execute("select source_uuid,target_uuid,status from peer_grants")
    ]
    forwards = [
        {"id": r[0], "box": r[1], "state": r[2], "port": r[3]}
        for r in con.execute("select forward_id,box_uuid,state,listen_port from forward_claims")
    ]
    con.close()
    return {"peers": peers, "forwards": forwards}


def plan() -> dict:
    sha = run(["sha256sum", str(CAND / "boxweave")]).stdout.split()[0]
    if sha != CSHA:
        raise SystemExit(f"candidate digest mismatch {sha}")
    result = run(
        [
            str(CAND / "install.sh"),
            "--upgrade",
            "--plan",
            "--lan-uplink",
            UPLINK,
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(CAND / "boxweave"),
            "--sha256",
            sha,
        ]
    )
    text = (result.stdout or "") + "\n" + (result.stderr or "")
    print("PLAN_RC", result.returncode, flush=True)
    print("PLAN_STDOUT", result.stdout, flush=True)
    print("PLAN_STDERR", result.stderr, flush=True)
    marker = "LAN_PREPARATION_REQUIRED"
    counts = None
    if marker in text:
        idx = text.index(marker)
        counts = text[idx : idx + 120].splitlines()[0]
    original = None
    for line in text.splitlines():
        if "LAN_MIGRATION" in line or "DEPENDENCY_REVIEW_REQUIRED" in line or "unverified empty LAN bridge" in line:
            original = line
            break
    return {
        "rc": result.returncode,
        "original": original,
        "lan_preparation_required": counts,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-populated-v171-lab":
        raise SystemExit("usage: pr333_a9_prep_diag_v171.py --exact-populated-v171-lab CASE")
    case = sys.argv[2]
    if case not in CASES:
        raise SystemExit("CASE must be running, peer, forward or combined")
    names = CASES[case]
    info = run(["/usr/local/bin/boxweave", "build-info"])
    print("BUILD_INFO", info.stdout.strip(), info.stderr.strip(), flush=True)
    before = inventory()
    print("INVENTORY_BEFORE", json.dumps(before, sort_keys=True), flush=True)
    print("CLAIMS_BEFORE", json.dumps(claims(), sort_keys=True), flush=True)
    token = token_from_receipt(RECEIPT)
    created_forward = None
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        ids = {}
        for name in names:
            if name not in boxes:
                raise SystemExit(f"missing box {name}")
            ids[name] = boxes[name]["box_id"]
            current = boxes[name]
            state = str(current.get("native_state") or current.get("state") or "")
            if state != "Running":
                succeed(client, "box_start", {"box_id": ids[name]}, f"pr333-a9v-{case}-start-{name}-20261221a")
            succeed(
                client,
                "box_wait_ready",
                {"box_id": ids[name], "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9v-{case}-ready-{name}-20261221a",
            )
        if case in ("peer", "combined"):
            succeed(
                client,
                "box_peer_set",
                {"source_box_id": ids[names[0]], "target_box_id": ids[names[1]], "allow": True},
                f"pr333-a9v-{case}-grant-20261221a",
            )
        if case in ("forward", "combined"):
            port = PORTS[case]
            succeed(
                client,
                "box_exec",
                {"box_id": ids[names[0]], "argv": ["python3", "-c", LISTEN, str(port)], "timeout_ms": 20000},
                f"pr333-a9v-{case}-listen-20261221a",
            )
            created = succeed(
                client,
                "endpoint_forward_create",
                {
                    "box_id": ids[names[0]],
                    "endpoints": {
                        "listen": {"type": "tcp", "address": "127.0.0.1", "port": port},
                        "connect": {"type": "tcp", "port": port},
                    },
                },
                f"pr333-a9v-{case}-forward-20261221a",
            )
            created_forward = created.get("forward_id") or created.get("id")
        print("CLAIMS_LIVE", json.dumps(claims(), sort_keys=True), flush=True)
        print("INVENTORY_LIVE", json.dumps(inventory(), sort_keys=True), flush=True)
        recorded = plan()
        if case in ("peer", "combined"):
            succeed(
                client,
                "box_peer_set",
                {"source_box_id": ids[names[0]], "target_box_id": ids[names[1]], "allow": False},
                f"pr333-a9v-{case}-revoke-20261221a",
            )
        if created_forward:
            succeed(
                client,
                "endpoint_forward_delete",
                {"forward_id": created_forward},
                f"pr333-a9v-{case}-forward-del-20261221a",
            )
        for name in names:
            succeed(
                client,
                "box_update",
                {"box_id": ids[name], "boot.autostart": False},
                f"pr333-a9v-{case}-autostart-off-{name}-20261221a",
            )
            succeed(
                client,
                "box_stop",
                {"box_id": ids[name], "timeout_seconds": 30},
                f"pr333-a9v-{case}-stop-{name}-20261221a",
            )
    after = inventory()
    print("INVENTORY_AFTER", json.dumps(after, sort_keys=True), flush=True)
    print("CLAIMS_AFTER", json.dumps(claims(), sort_keys=True), flush=True)
    before_ids = {row["name"]: row["uuid"] for row in before["boxes"]}
    after_ids = {row["name"]: row["uuid"] for row in after["boxes"]}
    if before_ids != after_ids:
        raise SystemExit("UUID drift during diagnostic")
    report = {
        "case": case,
        "recreated_claims": case in ("peer", "forward", "combined"),
        "preserved_original_ids": False,
        "plan": recorded,
        "forward_id": created_forward,
    }
    Path(f"/root/pr333/a9v-{case}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(
        "PR333_A9_PREP_DIAG_V171=RECORDED",
        json.dumps(
            {
                "case": case,
                "rc": recorded["rc"],
                "counts": recorded["lan_preparation_required"],
                "original": recorded["original"],
            },
            sort_keys=True,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
