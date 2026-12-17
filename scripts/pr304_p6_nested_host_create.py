#!/usr/bin/env python3
"""P6.1 step A: create a nesting-capable host Box on a topology-lan-v1 lab.

Requires root, installed topology-lan-v1, private token, mcp_testkit.
Creates one disposable nesting Box sized for an inner Incus+BoxWeave install.
Does not install the inner controller (see pr304_p6_nested_l01.sh).
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import sys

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

NAME = os.environ.get("BOXWEAVE_PR304_P61_HOST", "pr304-p61-host")
KEY_PREFIX = os.environ.get("BOXWEAVE_PR304_P61_KEY_PREFIX", "pr304-p61-")
assert re.fullmatch(r"[A-Za-z0-9._-]{4,48}", KEY_PREFIX), KEY_PREFIX
OUT = pathlib.Path(
    os.environ.get("BOXWEAVE_PR304_P61_OUT", "/root/pr304-p4/p61-host.json")
)

with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project

    result = m.call(
        "box_create",
        {
            "name": NAME,
            "cpu": 2,
            "memory_mib": 3072,
            "disk_gib": 20,
            "internet": True,
            "start": True,
            "security.nesting": True,
            "boot.autostart": False,
            "idempotency_key": KEY_PREFIX + "create-host",
            "work_ref": "pr304/p61-host",
            "agent_ref": "pr304-p6",
        },
    ).structured
    oid = result["operation_id"]
    assert re.fullmatch(r"[0-9a-f]{32}", oid), result
    assert not result.get("duplicate"), result
    print("P61_ORIGINAL=create-host:" + oid, flush=True)
    waited = m.poll_operation(oid, seconds=420)
    assert waited["state"] == "SUCCEEDED", waited
    box_id = None
    for res in waited.get("resources") or []:
        if res.get("type") == "box":
            box_id = res.get("id")
            break
    if not box_id:
        # Fall back to list by name via native.
        import subprocess

        out = subprocess.check_output(
            [
                "incus",
                "list",
                NAME,
                "--project",
                project,
                "--format",
                "csv",
                "-c",
                "n,u",
            ],
            text=True,
        )
        m_uuid = re.search(
            r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
            out,
            re.I,
        )
        assert m_uuid, out
        box_id = m_uuid.group(1)
    ready_admit = m.call(
        "box_wait_ready",
        {
            "box_id": box_id,
            "idempotency_key": KEY_PREFIX + "wait-host",
            "work_ref": "pr304/p61-host",
            "agent_ref": "pr304-p6",
        },
    ).structured
    wait_oid = ready_admit.get("operation_id")
    assert re.fullmatch(r"[0-9a-f]{32}", wait_oid or ""), ready_admit
    print("P61_ORIGINAL=wait-host:" + wait_oid, flush=True)
    ready = m.poll_operation(wait_oid, seconds=420)
    assert ready["state"] == "SUCCEEDED", ready
    print("P61_WAIT=" + json.dumps(ready, sort_keys=True), flush=True)

payload = {
    "name": NAME,
    "box_id": box_id,
    "create_operation_id": oid,
    "wait_operation_id": wait_oid,
    "project": project,
    "bridge": bridge,
    "parent_identity": installed.get("identity"),
    "parent_table": installed.get("table"),
}
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print("P61_HOST_JSON=" + str(OUT), flush=True)
print("P6_1_NESTED_HOST_CREATE_PASS", flush=True)
