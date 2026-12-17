#!/usr/bin/env python3
"""P4.2: after upgrade+migrate, prove topology LAN allow and preserved inventory."""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import subprocess
import sys
import time

assert os.geteuid() == 0
assert len(sys.argv) == 2
pre = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))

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
assert pre["project"] == project and pre["bridge"] == bridge
assert set(pre["boxes"]) >= {"wan-on", "wan-off", "peer-a", "peer-b"}

lan4 = pre["lan4"]
BOX_PREFIX = "pr304-p42-"


def run(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def must_run(*argv: str, timeout: int = 60) -> str:
    result = run(*argv, timeout=timeout)
    assert result.returncode == 0, (argv, result.stdout, result.stderr)
    return result.stdout


def guest(name: str, *argv: str, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["incus", "exec", name, "--project", project, "--", *argv],
        text=True,
        capture_output=True,
        timeout=timeout,
    )


# Boxes must be Running for packet proof (migrate stopped them).
for key, box_id in pre["boxes"].items():
    name = BOX_PREFIX + key
    st = must_run("incus", "list", name, "--project", project, "--format", "csv", "-c", "n,s,u")
    assert name in st and "RUNNING" in st.upper(), st
    print("P42_BOX_RUNNING=" + key + ":" + box_id, flush=True)

on = BOX_PREFIX + "wan-on"
# Guest networking can lag start; wait for a default route before claims.
ready = False
for _ in range(60):
    routes = guest(on, "ip", "-4", "route", "show", "default", timeout=30)
    if routes.returncode == 0 and "default" in routes.stdout:
        ready = True
        break
    time.sleep(2)
assert ready, "wan-on default route missing after start"
print("P42_GUEST_DEFAULT_ROUTE_READY", flush=True)

p4 = guest(on, "ping", "-c", "2", "-W", "3", lan4)
assert p4.returncode == 0, ("post-migrate wan-on lan4", p4.stdout, p4.stderr)
print("P42_POST_LAN_ALLOW_PASS=ipv4", flush=True)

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
    "post wan-on https",
    wan_on.stdout,
    wan_on.stderr,
)
print("P42_POST_WAN_ALLOW_PASS", flush=True)

off = BOX_PREFIX + "wan-off"
deny = guest(off, "sh", "-c", https_probe, timeout=180)
assert deny.returncode != 0 or "CURL_EXIT:0" not in deny.stdout, (
    "internet=false must still deny WAN",
    deny.stdout,
    deny.stderr,
)
print("P42_POST_WAN_DENY_PASS", flush=True)

deny_lan = guest(off, "ping", "-c", "2", "-W", "3", lan4)
assert deny_lan.returncode != 0, ("internet=false must deny LAN", deny_lan.stdout, deny_lan.stderr)
print("P42_POST_LAN_DENY_PASS=internet-false", flush=True)

# Volume still present.
vols = must_run("incus", "storage", "volume", "list", "default", "--project", project, "--format", "csv")
assert BOX_PREFIX + "data" in vols or pre["volume_id"][:8] in vols, vols
print("P42_VOLUME_PRESERVED_PASS", flush=True)

tables = must_run("nft", "list", "tables")
assert "table inet " + installed["table"] in tables, tables
print("P42_GUARD_TABLE_PRESENT=" + installed["table"], flush=True)
print("P4_2_POST_MIGRATE_PACKETS_PASS", flush=True)
