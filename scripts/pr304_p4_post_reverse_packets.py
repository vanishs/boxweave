#!/usr/bin/env python3
"""P4.3: after reverse migrate, prove legacy LAN deny and absent topology policy."""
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
policy_path = pathlib.Path(
    "/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"
)
assert not policy_path.exists(), "topology policy must be absent after reverse"
assert pre["project"] == project
assert set(pre["boxes"]) >= {"wan-on", "wan-off"}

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


for key in ("wan-on", "wan-off"):
    name = BOX_PREFIX + key
    st = must_run("incus", "list", name, "--project", project, "--format", "csv", "-c", "n,s")
    assert name in st and "RUNNING" in st.upper(), st

on = BOX_PREFIX + "wan-on"
ready = False
for _ in range(60):
    routes = guest(on, "ip", "-4", "route", "show", "default", timeout=30)
    if routes.returncode == 0 and "default" in routes.stdout:
        ready = True
        break
    time.sleep(2)
assert ready, "wan-on default route missing after start"
print("P43_GUEST_DEFAULT_ROUTE_READY", flush=True)

# Legacy blocked-ranges: ordinary LAN denied for internet=true.
lan_deny = guest(on, "ping", "-c", "2", "-W", "3", lan4)
assert lan_deny.returncode != 0, ("legacy must deny LAN after reverse", lan_deny.stdout, lan_deny.stderr)
print("P43_POST_REVERSE_LAN_DENY_PASS", flush=True)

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
    "wan-on https after reverse",
    wan_on.stdout,
    wan_on.stderr,
)
print("P43_POST_REVERSE_WAN_ALLOW_PASS", flush=True)

off = BOX_PREFIX + "wan-off"
deny = guest(off, "sh", "-c", https_probe, timeout=180)
assert deny.returncode != 0 or "CURL_EXIT:0" not in deny.stdout, (
    "internet=false must deny WAN after reverse",
    deny.stdout,
    deny.stderr,
)
print("P43_POST_REVERSE_WAN_DENY_PASS", flush=True)

# Topology guard table must be gone (legacy peer guard may remain).
tables = must_run("nft", "list", "tables")
assert "bw_lan_" not in tables, ("LAN guard table must be removed", tables)
print("P43_LAN_GUARD_ABSENT_PASS", flush=True)
print("P4_3_POST_REVERSE_PACKETS_PASS", flush=True)
