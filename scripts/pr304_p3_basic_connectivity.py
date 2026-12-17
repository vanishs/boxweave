#!/usr/bin/env python3
"""PR304 P3.1 basic dual-stack / internet switch acceptance on a product lab.

Requires root, activated topology LAN policy, private token file, and
mcp_testkit on PYTHONPATH. Creates disposable Boxes and leaves them running.
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import subprocess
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

ops: dict[str, str] = {}
boxes: dict[str, str] = {}

with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project

    def admit(tool: str, key: str, **args):
        result = m.call(
            tool,
            dict(
                args,
                idempotency_key="pr304-p31-" + key,
                work_ref="pr304-p3-basic",
                agent_ref="pr304-p3",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        assert not result.get("duplicate"), key
        ops[key] = oid
        print("P31_ORIGINAL=" + key + ":" + oid, flush=True)
        return oid

    def wait(oid: str, seconds: float = 240):
        result = m.poll_operation(oid, seconds=seconds)
        assert result["operation_id"] == oid and result["state"] == "SUCCEEDED", result
        return result

    def guest(name: str, *argv: str, timeout: int = 90) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["incus", "exec", name, "--project", project, "--", *argv],
            text=True,
            capture_output=True,
            timeout=timeout,
        )

    gw4 = subprocess.check_output(
        ["incus", "network", "get", bridge, "ipv4.address"], text=True
    ).strip().split("/")[0]
    gw6 = subprocess.check_output(
        ["incus", "network", "get", bridge, "ipv6.address"], text=True
    ).strip().split("/")[0]
    assert gw4 and ":" in gw6

    # Create internet=true and internet=false Boxes.
    for key, internet in (("wan-on", True), ("wan-off", False)):
        name = "pr304-p31-" + key
        oid = admit(
            "box_create",
            "create-" + key,
            name=name,
            cpu=1,
            memory_mib=512,
            disk_gib=4,
            internet=internet,
            start=True,
        )
        result = wait(oid, seconds=300)
        box_id = result.get("box_id") or result.get("box_uuid")
        if not box_id:
            for res in result.get("resources", []):
                if res.get("role") == "created" and res.get("type") == "box":
                    box_id = res.get("id")
                    break
        assert re.fullmatch(r"[0-9a-f-]{36}", str(box_id)), result
        boxes[key] = str(box_id)
        ready = admit("box_wait_ready", "ready-" + key, box_id=boxes[key])
        wait(ready, seconds=180)
        print("P31_BOX=" + key + ":" + boxes[key], flush=True)

    # Independent positive LAN reachability to the owner bridge gateway.
    for key in ("wan-on", "wan-off"):
        name = "pr304-p31-" + key
        p4 = guest(name, "ping", "-c", "2", "-W", "3", gw4)
        assert p4.returncode == 0, (key, "ipv4", p4.stdout, p4.stderr)
        p6 = guest(name, "ping", "-c", "2", "-W", "3", gw6)
        if p6.returncode != 0:
            p6 = guest(name, "ping6", "-c", "2", "-W", "3", gw6)
        assert p6.returncode == 0, (key, "ipv6", p6.stdout, p6.stderr)
        print("P31_LAN_GATEWAY_PASS=" + key, flush=True)

    # WAN: internet=true should reach an ordinary HTTPS target; internet=false must not.
    # Prove the destination responds from the host namespace before claiming a guest drop.
    host_probe = subprocess.run(
        ["curl", "-fsS", "--max-time", "15", "-o", "/dev/null", "-w", "%{http_code}",
         "https://example.com/"],
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert host_probe.returncode == 0 and host_probe.stdout.strip() in {"200", "301", "302"}, host_probe

    https_probe = (
        "set -e; "
        "if ! command -v curl >/dev/null; then "
        "  if command -v apk >/dev/null; then apk add --no-cache curl >/dev/null; "
        "  elif command -v apt-get >/dev/null; then apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl >/dev/null; "
        "  else exit 97; fi; "
        "fi; "
        "curl -fsS --max-time 15 -o /dev/null https://example.com/"
    )
    wan_on = guest("pr304-p31-wan-on", "sh", "-c", https_probe, timeout=180)
    assert wan_on.returncode == 0, ("wan-on https", wan_on.stdout, wan_on.stderr)
    print("P31_WAN_ALLOW_PASS", flush=True)

    deny = guest("pr304-p31-wan-off", "sh", "-c", https_probe, timeout=180)
    assert deny.returncode != 0, ("internet=false must deny WAN", deny.stdout, deny.stderr)
    print("P31_WAN_DENY_PASS", flush=True)

    # Unsolicited host metadata path must not succeed.
    meta = guest(
        "pr304-p31-wan-on",
        "sh", "-c",
        "curl -fsS --max-time 5 -o /dev/null http://169.254.169.254/",
        timeout=30,
    )
    assert meta.returncode != 0, ("metadata must be refused", meta.stdout, meta.stderr)
    print("P31_METADATA_DENY_PASS", flush=True)

    # Guard table still present after traffic.
    tables = subprocess.check_output(["nft", "list", "tables"], text=True)
    assert "table inet " + installed["table"] in tables, tables
    print("P31_GUARD_TABLE_PRESENT=" + installed["table"], flush=True)
    print("P3_1_BASIC_CONNECTIVITY_PASS", flush=True)
