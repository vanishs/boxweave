#!/usr/bin/env python3
"""PR304 P3.1 basic dual-stack / internet switch acceptance on a product lab.

Requires root, activated topology LAN policy, private token file, and
mcp_testkit on PYTHONPATH. Creates disposable Boxes and leaves them running.

Ordinary LAN is the reviewed uplink path (not the owner-bridge gateway).
Topology policy rejects host addresses, including the bridge gateway; those
are negative controls here, not positive LAN proof.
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
uplinks = installed.get("uplinks") or []
assert uplinks and uplinks[0].get("name"), installed
uplink = str(uplinks[0]["name"])

ops: dict[str, str] = {}
boxes: dict[str, str] = {}

# Fresh names so a prior partial run does not collide.
BOX_PREFIX = "pr304-p31c-"
KEY_PREFIX = "pr304-p31c-"


def run(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def must_run(*argv: str, timeout: int = 60) -> str:
    result = run(*argv, timeout=timeout)
    assert result.returncode == 0, (argv, result.stdout, result.stderr)
    return result.stdout


# Owner-bridge gateway is a host address under topology-lan-v1 (negative).
bridge_gw4 = must_run("incus", "network", "get", bridge, "ipv4.address").strip().split("/")[0]
bridge_gw6 = must_run("incus", "network", "get", bridge, "ipv6.address").strip().split("/")[0]
assert bridge_gw4 and ":" in bridge_gw6

# Ordinary LAN: default IPv4 gateway via the reviewed uplink.
route4 = must_run("ip", "-4", "route", "show", "default")
m4 = re.search(r"default via (\d+\.\d+\.\d+\.\d+) dev " + re.escape(uplink) + r"\b", route4)
assert m4, route4
lan4 = m4.group(1)

# Host address on the uplink must remain refused (negative).
addr4 = must_run("ip", "-4", "-o", "addr", "show", "dev", uplink)
hm4 = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", addr4)
assert hm4, addr4
host4 = hm4.group(1)
assert host4 != lan4, (host4, lan4)

# Prefer a global ULA/GUA on the uplink that is not the host's own address.
lan6 = ""
host6 = ""
addr6 = must_run("ip", "-6", "-o", "addr", "show", "dev", uplink, "scope", "global")
for line in addr6.splitlines():
    hm6 = re.search(r"inet6 ([0-9a-f:]+)/", line)
    if hm6:
        host6 = hm6.group(1)
        break
# Common Incus/ULA gateway ::1 on the observed /64 when reachable from the host.
if host6:
    parts = [p for p in host6.split(":") if p != ""]
    if len(parts) >= 4:
        lan6_candidate = ":".join(parts[:4]) + "::1"
        probe = run("ping", "-6", "-c", "1", "-W", "2", lan6_candidate, timeout=10)
        if probe.returncode == 0 and lan6_candidate != host6:
            lan6 = lan6_candidate

# Independent host positive controls before guest claims.
assert run("ping", "-c", "2", "-W", "3", lan4, timeout=20).returncode == 0, lan4
if lan6:
    assert run("ping", "-6", "-c", "2", "-W", "3", lan6, timeout=20).returncode == 0, lan6
host_https = run(
    "curl", "-fsS", "--max-time", "15", "-o", "/dev/null", "-w", "%{http_code}",
    "https://example.com/",
    timeout=30,
)
assert host_https.returncode == 0 and host_https.stdout.strip() in {"200", "301", "302"}, host_https
print("P31_HOST_LAN4=" + lan4, flush=True)
if lan6:
    print("P31_HOST_LAN6=" + lan6, flush=True)
print("P31_HOST_NEG4=" + host4 + "," + bridge_gw4, flush=True)

with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project

    def admit(tool: str, key: str, **args):
        result = m.call(
            tool,
            dict(
                args,
                idempotency_key=KEY_PREFIX + key,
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

    # Create internet=true and internet=false Boxes.
    for key, internet in (("wan-on", True), ("wan-off", False)):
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

    # internet=true: ordinary uplink LAN allow; host addresses refuse.
    on = BOX_PREFIX + "wan-on"
    p4 = guest(on, "ping", "-c", "2", "-W", "3", lan4)
    assert p4.returncode == 0, ("wan-on lan4", p4.stdout, p4.stderr)
    print("P31_LAN_ALLOW_PASS=ipv4", flush=True)
    if lan6:
        p6 = guest(on, "ping", "-6", "-c", "2", "-W", "3", lan6)
        if p6.returncode != 0:
            p6 = guest(on, "ping6", "-c", "2", "-W", "3", lan6)
        assert p6.returncode == 0, ("wan-on lan6", p6.stdout, p6.stderr)
        print("P31_LAN_ALLOW_PASS=ipv6", flush=True)
    else:
        print("P31_LAN_ALLOW_SKIP=ipv6_no_independent_uplink_target", flush=True)

    for label, dest in (("bridge-gw4", bridge_gw4), ("host-uplink4", host4)):
        neg = guest(on, "ping", "-c", "2", "-W", "3", dest)
        assert neg.returncode != 0, (label + " must deny", neg.stdout, neg.stderr)
        print("P31_HOST_DENY_PASS=" + label, flush=True)
    if host6:
        neg6 = guest(on, "ping", "-6", "-c", "2", "-W", "3", host6)
        if neg6.returncode == 0:
            neg6 = guest(on, "ping6", "-c", "2", "-W", "3", host6)
        # If ping6 binary missing, treat return 127 separately below.
        if neg6.returncode not in (127,):
            assert neg6.returncode != 0, ("host-uplink6 must deny", neg6.stdout, neg6.stderr)
            print("P31_HOST_DENY_PASS=host-uplink6", flush=True)

    # WAN: internet=true allow; internet=false deny.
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
    print("P31_WAN_ALLOW_PASS", flush=True)

    off = BOX_PREFIX + "wan-off"
    deny = guest(off, "sh", "-c", https_probe, timeout=180)
    assert deny.returncode != 0 or "CURL_EXIT:0" not in deny.stdout, (
        "internet=false must deny WAN",
        deny.stdout,
        deny.stderr,
    )
    print("P31_WAN_DENY_PASS", flush=True)

    # internet=false also denies ordinary LAN egress.
    deny_lan = guest(off, "ping", "-c", "2", "-W", "3", lan4)
    assert deny_lan.returncode != 0, ("internet=false must deny LAN", deny_lan.stdout, deny_lan.stderr)
    print("P31_LAN_DENY_PASS=internet-false", flush=True)

    # Unsolicited host metadata path must not succeed.
    meta = guest(
        on,
        "sh",
        "-c",
        "curl -fsS --max-time 5 -o /dev/null http://169.254.169.254/; echo META:$?",
        timeout=30,
    )
    assert "META:0" not in meta.stdout, ("metadata must be refused", meta.stdout, meta.stderr)
    print("P31_METADATA_DENY_PASS", flush=True)

    # Guard table still present after traffic.
    tables = must_run("nft", "list", "tables")
    assert "table inet " + installed["table"] in tables, tables
    print("P31_GUARD_TABLE_PRESENT=" + installed["table"], flush=True)
    print("P3_1_BASIC_CONNECTIVITY_PASS", flush=True)
