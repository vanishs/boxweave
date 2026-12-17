#!/usr/bin/env python3
"""P6.1: layer-local Peer positive/negative on an inner topology-lan-v1 controller.

Requires root on the nesting host, installed topology-lan-v1, private token,
mcp_testkit. Creates two disposable internet=true Boxes, grants a→b Peer,
proves ICMP allow and reverse deny, then cleans up Peers (leaves Boxes).
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import subprocess
import sys
import time

from mcp_testkit import LoopbackMCP

assert os.geteuid() == 0
assert len(sys.argv) == 2
token_path = pathlib.Path(sys.argv[1])
assert token_path.is_file() and token_path.stat().st_mode & 0o077 == 0
token = token_path.read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

uid = pwd.getpwnam("boxweave").pw_uid
project = "user-" + str(uid)
bridge = "incusbr-" + str(uid)
policy_path = pathlib.Path(
    "/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"
)
assert policy_path.is_file()
installed = json.loads(policy_path.read_text(encoding="utf-8"))
assert installed.get("identity") == "topology-lan-v1"
assert installed.get("project") == project and installed.get("bridge") == bridge

KEY = "pr304-p61-peer-"
OUT = pathlib.Path(
    os.environ.get("BOXWEAVE_PR304_P61_PEER_OUT", "/root/pr304-p61/peer-matrix.json")
)
OUT.parent.mkdir(parents=True, exist_ok=True)


def wait_ip(name: str, seconds: int = 90) -> str:
    deadline = time.time() + seconds
    while time.time() < deadline:
        out = subprocess.check_output(
            [
                "incus",
                "list",
                name,
                "--project",
                project,
                "--format",
                "csv",
                "-c",
                "4",
            ],
            text=True,
        ).strip()
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
        time.sleep(2)
    raise AssertionError("no ipv4 for " + name + ": " + out)


def guest_ping(src: str, dst_ip: str, expect_ok: bool) -> None:
    cmd = [
        "incus",
        "exec",
        src,
        "--project",
        project,
        "--",
        "ping",
        "-c",
        "2",
        "-W",
        "2",
        dst_ip,
    ]
    rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if expect_ok:
        assert rc == 0, (src, dst_ip, rc)
    else:
        assert rc != 0, (src, dst_ip, rc)


with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project

    boxes = {}
    for label in ("a", "b"):
        name = "pr304-p61-" + label
        result = m.call(
            "box_create",
            {
                "name": name,
                "cpu": 1,
                "memory_mib": 256,
                "disk_gib": 2,
                "internet": True,
                "start": True,
                "boot.autostart": False,
                # Inherit nesting-host enforce label; generated/unconfined
                # transitions fail under INCUS_SECURITY_APPARMOR=false.
                "lxc.apparmor.profile": "unchanged",
                "idempotency_key": KEY + "create-" + label,
                "work_ref": "pr304/p61-peer",
                "agent_ref": "pr304-p6",
            },
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        waited = m.poll_operation(oid, seconds=300)
        assert waited["state"] == "SUCCEEDED", waited
        box_id = None
        for res in waited.get("resources") or []:
            if res.get("type") == "box":
                box_id = res.get("id")
                break
        assert box_id, waited
        ready = m.call(
            "box_wait_ready",
            {
                "box_id": box_id,
                "idempotency_key": KEY + "wait-" + label,
                "work_ref": "pr304/p61-peer",
                "agent_ref": "pr304-p6",
            },
        ).structured
        wait_oid = ready["operation_id"]
        ready_done = m.poll_operation(wait_oid, seconds=300)
        assert ready_done["state"] == "SUCCEEDED", ready_done
        ip = wait_ip(name)
        boxes[label] = {"name": name, "box_id": box_id, "ipv4": ip}
        print("P61_BOX=" + label + " " + box_id + " " + ip, flush=True)

    # Default isolation: a→b denied before grant.
    guest_ping(boxes["a"]["name"], boxes["b"]["ipv4"], expect_ok=False)
    print("P6_1_DEFAULT_DENY_PASS", flush=True)

    grant = m.call(
        "box_peer_set",
        {
            "source_box_id": boxes["a"]["box_id"],
            "target_box_id": boxes["b"]["box_id"],
            "allow": True,
            "idempotency_key": KEY + "grant-a-b",
            "work_ref": "pr304/p61-peer",
            "agent_ref": "pr304-p6",
        },
    ).structured
    goid = grant["operation_id"]
    gwait = m.poll_operation(goid, seconds=180)
    assert gwait["state"] == "SUCCEEDED", gwait
    print("P61_ORIGINAL=grant-a-b:" + goid, flush=True)

    guest_ping(boxes["a"]["name"], boxes["b"]["ipv4"], expect_ok=True)
    print("P6_1_PEER_FORWARD_PASS", flush=True)
    guest_ping(boxes["b"]["name"], boxes["a"]["ipv4"], expect_ok=False)
    print("P6_1_PEER_REVERSE_DENY_PASS", flush=True)

    revoke = m.call(
        "box_peer_set",
        {
            "source_box_id": boxes["a"]["box_id"],
            "target_box_id": boxes["b"]["box_id"],
            "allow": False,
            "idempotency_key": KEY + "revoke-a-b",
            "work_ref": "pr304/p61-peer",
            "agent_ref": "pr304-p6",
        },
    ).structured
    roid = revoke["operation_id"]
    rwait = m.poll_operation(roid, seconds=180)
    assert rwait["state"] == "SUCCEEDED", rwait
    guest_ping(boxes["a"]["name"], boxes["b"]["ipv4"], expect_ok=False)
    print("P6_1_PEER_REVOKE_DENY_PASS", flush=True)

payload = {
    "project": project,
    "bridge": bridge,
    "identity": installed.get("identity"),
    "table": installed.get("table"),
    "boxes": boxes,
}
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print("P61_PEER_JSON=" + str(OUT), flush=True)
print("P6_1_NESTED_PEER_MATRIX_PASS", flush=True)
