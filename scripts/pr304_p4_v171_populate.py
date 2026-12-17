#!/usr/bin/env python3
"""P4.2: populate published v1.7.1 before candidate upgrade.

Requires root, active boxweave.service, absent topology LAN policy,
private token file, and mcp_testkit on PYTHONPATH.

Creates disposable Boxes (internet on/off), Peer grant+revoke residue,
a Volume, a loopback Forward, and records pre-upgrade packet evidence
under legacy blocked-ranges (ordinary LAN denied for internet=true).
Leaves Boxes running for the reviewed forward upgrade.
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
assert not policy_path.exists(), "populate requires absent topology LAN policy (legacy)"

BOX_PREFIX = "pr304-p42-"
KEY_PREFIX = "pr304-p42-"
OUT = pathlib.Path("/root/pr304-p4/p42-pre-upgrade.json")


def run(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def must_run(*argv: str, timeout: int = 60) -> str:
    result = run(*argv, timeout=timeout)
    assert result.returncode == 0, (argv, result.stdout, result.stderr)
    return result.stdout


# Ordinary LAN via default route on eth0 (legacy still blocks this for Boxes).
route4 = must_run("ip", "-4", "route", "show", "default")
m4 = re.search(r"default via (\d+\.\d+\.\d+\.\d+) dev eth0\b", route4)
assert m4, route4
lan4 = m4.group(1)
assert run("ping", "-c", "2", "-W", "3", lan4, timeout=20).returncode == 0, lan4
print("P42_HOST_LAN4=" + lan4, flush=True)

with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project
    build = must_run("/usr/local/bin/boxweave", "build-info")
    assert '"version":"1.7.1"' in build.replace(" ", ""), build

    def admit(tool: str, key: str, **args):
        result = m.call(
            tool,
            dict(
                args,
                idempotency_key=KEY_PREFIX + key,
                work_ref="pr304/p42-populate",
                agent_ref="pr304-p42",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        assert not result.get("duplicate"), key
        print("P42_ORIGINAL=" + key + ":" + oid, flush=True)
        return oid

    def wait(oid: str, seconds: float = 300):
        result = m.poll_operation(oid, seconds=seconds)
        assert result["operation_id"] == oid and result["state"] == "SUCCEEDED", result
        return result

    def box_id_from(op: dict) -> str:
        box_id = op.get("box_id") or op.get("box_uuid")
        if not box_id:
            for res in op.get("resources", []):
                if res.get("role") in ("created", "affected") and res.get("type") == "box":
                    box_id = res.get("id")
                    break
        assert re.fullmatch(r"[0-9a-f-]{36}", str(box_id)), op
        return str(box_id)

    boxes: dict[str, str] = {}
    # internet on/off + boot.autostart residue on one Box.
    for key, internet, autostart in (
        ("wan-on", True, True),
        ("wan-off", False, False),
        ("peer-a", True, False),
        ("peer-b", True, False),
    ):
        name = BOX_PREFIX + key
        oid = admit(
            "box_create",
            "create-" + key,
            name=name,
            cpu=1,
            memory_mib=512,
            disk_gib=4,
            internet=internet,
            start=True,
            **({"boot.autostart": True} if autostart else {}),
        )
        boxes[key] = box_id_from(wait(oid, seconds=360))
        wait(admit("box_wait_ready", "ready-" + key, box_id=boxes[key]), seconds=240)
        print("P42_BOX=" + key + ":" + boxes[key], flush=True)

    # Peer grant then revoke leaves ledger history; re-grant for migrate inventory.
    wait(
        admit(
            "box_peer_set",
            "grant-ab",
            source_box_id=boxes["peer-a"],
            target_box_id=boxes["peer-b"],
            allow=True,
        ),
        seconds=180,
    )
    wait(
        admit(
            "box_peer_set",
            "revoke-ab",
            source_box_id=boxes["peer-a"],
            target_box_id=boxes["peer-b"],
            allow=False,
        ),
        seconds=180,
    )
    wait(
        admit(
            "box_peer_set",
            "regrant-ab",
            source_box_id=boxes["peer-a"],
            target_box_id=boxes["peer-b"],
            allow=True,
        ),
        seconds=180,
    )
    print("P42_PEER_GRANT_REVOKE_REGRANT_PASS", flush=True)

    # Independent Volume retained across upgrade.
    vol_op = wait(
        admit(
            "volume_apply",
            "vol-create",
            action="create",
            name=BOX_PREFIX + "data",
            size_gib=1,
        ),
        seconds=180,
    )
    volume_id = vol_op.get("volume_id")
    if not volume_id:
        for res in vol_op.get("resources", []):
            if res.get("type") == "volume":
                volume_id = res.get("id")
                break
    assert volume_id, vol_op
    print("P42_VOLUME=" + str(volume_id), flush=True)

    # Loopback TCP Forward on wan-on (product endpoint_forward_* contract).
    fwd = wait(
        admit(
            "endpoint_forward_create",
            "fwd-tcp",
            box_id=boxes["wan-on"],
            endpoints={
                "listen": {"type": "tcp", "address": "127.0.0.1", "port": 18080},
                "connect": {"type": "tcp", "port": 8080},
            },
        ),
        seconds=180,
    )
    forward_id = fwd.get("forward_id") or fwd.get("endpoint_forward_id")
    if not forward_id:
        for res in fwd.get("resources", []):
            if "forward" in str(res.get("type", "")):
                forward_id = res.get("id")
                break
    print("P42_FORWARD=" + str(forward_id or "created"), flush=True)

    def guest(name: str, *argv: str, timeout: int = 90) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["incus", "exec", name, "--project", project, "--", *argv],
            text=True,
            capture_output=True,
            timeout=timeout,
        )

    on = BOX_PREFIX + "wan-on"
    # Legacy blocked-ranges: ordinary LAN must be denied for internet=true.
    lan_deny = guest(on, "ping", "-c", "2", "-W", "3", lan4)
    assert lan_deny.returncode != 0, ("legacy must deny LAN", lan_deny.stdout, lan_deny.stderr)
    print("P42_PRE_LEGACY_LAN_DENY_PASS", flush=True)

    https_probe = (
        "set -e; "
        "if ! command -v curl >/dev/null; then "
        "  if command -v apk >/dev/null; then apk add --no-cache curl >/dev/null; "
        "  elif command -v apt-get >/dev/null; then apt-get update -qq && "
        "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl >/dev/null; "
        "  else exit 97; fi; "
        "fi; "
        "curl -fsS --max-time 15 -o /dev/null https://example.com/; "
        "echo CURL_EXIT:$?"
    )
    wan_on = guest(on, "sh", "-c", https_probe, timeout=180)
    assert wan_on.returncode == 0 and "CURL_EXIT:0" in wan_on.stdout, (
        "wan-on https",
        wan_on.stdout,
        wan_on.stderr,
    )
    print("P42_PRE_WAN_ALLOW_PASS", flush=True)

    off = BOX_PREFIX + "wan-off"
    deny = guest(off, "sh", "-c", https_probe, timeout=180)
    assert deny.returncode != 0 or "CURL_EXIT:0" not in deny.stdout, (
        "internet=false must deny WAN",
        deny.stdout,
        deny.stderr,
    )
    print("P42_PRE_WAN_DENY_PASS", flush=True)

    # Capture native ACL / identity fingerprints for post-upgrade compare.
    acl_dump = must_run("incus", "network", "acl", "list", "--project", project, "--format", "json")
    nft_tables = must_run("nft", "list", "tables")
    inventory = {
        "project": project,
        "bridge": bridge,
        "lan4": lan4,
        "version": status.get("version"),
        "commit": status.get("commit") or status.get("build_commit"),
        "boxes": boxes,
        "volume_id": str(volume_id),
        "forward_id": str(forward_id or ""),
        "acl_list_json": json.loads(acl_dump),
        "nft_tables": nft_tables,
        "legacy_lan_deny": True,
        "wan_allow_internet_true": True,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(OUT, 0o600)
    print("P42_PRE_INVENTORY=" + str(OUT), flush=True)
    print("P4_2_V171_POPULATE_PASS", flush=True)
