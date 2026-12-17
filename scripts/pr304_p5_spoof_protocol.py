#!/usr/bin/env python3
"""P5.2: identity / anti-spoof / DHCP-DNS-RA on topology-lan-v1 lab fixtures.

Requires root and an installed topology-lan-v1 policy. Reuses the P4.2
upgrade-lab Boxes (pr304-p42-*) by default — does not create Boxes or
weaken address holds. Packet negatives prove Incus NIC anti-spoof and
topology host rejects; positives prove DHCP/DNS/RA/link-local.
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

assert os.geteuid() == 0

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

BOX_PREFIX = os.environ.get("BOXWEAVE_PR304_P52_PREFIX", "pr304-p42-")
A = BOX_PREFIX + "peer-a"
B = BOX_PREFIX + "peer-b"
ON = BOX_PREFIX + "wan-on"
PRE = pathlib.Path(os.environ.get("BOXWEAVE_PR304_P52_PRE", "/root/pr304-p4/p42-pre-upgrade.json"))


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


def device_get(name: str, key: str) -> str:
    return must_run(
        "incus", "config", "device", "get", name, "eth0", key, "--project", project
    ).strip()


def wait_default_route(name: str, seconds: int = 60) -> None:
    for _ in range(seconds // 2):
        r = guest(name, "ip", "-4", "route", "show", "default", timeout=30)
        if r.returncode == 0 and "default" in r.stdout:
            return
        time.sleep(2)
    raise AssertionError(name + " missing IPv4 default route")


def bridge_gw4() -> str:
    return must_run("incus", "network", "get", bridge, "ipv4.address").strip().split("/")[0]


def bridge_gw6() -> str:
    return must_run("incus", "network", "get", bridge, "ipv6.address").strip().split("/")[0]


# --- Running fixtures -------------------------------------------------------
for name in (A, B, ON):
    st = must_run("incus", "list", name, "--project", project, "--format", "csv", "-c", "ns")
    assert "RUNNING" in st.upper(), st
print("P5_2_FIXTURES_RUNNING_PASS", flush=True)

# --- Exact NIC identity / anti-spoof shape ----------------------------------
identities: dict[str, dict[str, str]] = {}
for name in (A, B, ON):
    uuid = must_run(
        "incus", "config", "get", name, "volatile.uuid", "--project", project
    ).strip()
    assert re.fullmatch(r"[0-9a-fA-F-]{36}", uuid), (name, uuid)
    for key in (
        "security.mac_filtering",
        "security.ipv4_filtering",
        "security.ipv6_filtering",
    ):
        assert device_get(name, key) == "true", (name, key)
    hwaddr = device_get(name, "hwaddr")
    ipv4 = device_get(name, "ipv4.address")
    network = device_get(name, "network")
    acls = device_get(name, "security.acls")
    assert hwaddr and ipv4 and network == bridge, (name, hwaddr, ipv4, network)
    assert acls and "bw-" in acls, (name, acls)
    identities[name] = {
        "uuid": uuid,
        "mac": hwaddr.lower(),
        "ipv4": ipv4,
        "acl": acls,
    }
    print(
        "P5_2_IDENTITY="
        + name
        + " uuid="
        + uuid
        + " mac="
        + hwaddr
        + " ipv4="
        + ipv4
        + " acl="
        + acls,
        flush=True,
    )
assert identities[A]["mac"] != identities[B]["mac"]
assert identities[A]["ipv4"] != identities[B]["ipv4"]
assert identities[A]["uuid"] != identities[B]["uuid"]
print("P5_2_IDENTITY_SHAPE_PASS", flush=True)

# Live lease must match the held static address.
for name, ident in identities.items():
    live = must_run(
        "incus", "list", name, "--project", project, "--format", "csv", "-c", "4"
    )
    assert ident["ipv4"] in live, (name, ident["ipv4"], live)
print("P5_2_LEASE_MATCH_PASS", flush=True)

wait_default_route(ON)
wait_default_route(A)

lan4 = ""
if PRE.is_file():
    lan4 = json.loads(PRE.read_text(encoding="utf-8")).get("lan4", "")
if not lan4:
    # Nested lab uplink LAN peer (same pattern as P4.2).
    routes = must_run("ip", "-4", "route", "show", "default")
    m = re.search(r"via (\S+) dev eth0", routes)
    assert m, routes
    lan4 = m.group(1)

gw4 = bridge_gw4()
gw6 = bridge_gw6()

# --- Positive infrastructure: DHCP default, DNS, RA, link-local -------------
# Default route already witnessed; DNS via owner bridge resolver.
dns = guest(ON, "nslookup", "example.com", gw4, timeout=60)
# Some images use busybox; fall back to getent/python.
if dns.returncode != 0:
    dns = guest(
        ON,
        "python3",
        "-c",
        "import socket; print(socket.getaddrinfo('example.com', 80)[0][4][0])",
        timeout=60,
    )
assert dns.returncode == 0, ("dns", dns.stdout, dns.stderr)
print("P5_2_DNS_PASS", flush=True)

# IPv6 RA / default route (stateful or SLAAC under Incus bridge).
v6def = None
for _ in range(30):
    r = guest(ON, "ip", "-6", "route", "show", "default", timeout=30)
    if r.returncode == 0 and "default" in r.stdout:
        v6def = r.stdout
        break
    time.sleep(2)
assert v6def is not None, "IPv6 default route / RA missing"
print("P5_2_IPV6_RA_DEFAULT_PASS", flush=True)

ll = guest(ON, "ip", "-6", "addr", "show", "dev", "eth0", "scope", "link", timeout=30)
assert ll.returncode == 0 and "fe80:" in ll.stdout.lower(), (ll.stdout, ll.stderr)
print("P5_2_IPV6_LINK_LOCAL_PASS", flush=True)

# Legitimate uplink LAN still allowed for internet=true.
assert guest(ON, "ping", "-c", "2", "-W", "3", lan4).returncode == 0
print("P5_2_LAN_POSITIVE_PASS", flush=True)

# --- Negatives: host-local bridge gateway + foreign prefix ------------------
assert guest(ON, "ping", "-c", "2", "-W", "3", gw4).returncode != 0
print("P5_2_HOST_GATEWAY_DENY_PASS", flush=True)

foreign = run("incus", "network", "get", "incusbr0", "ipv4.address")
if foreign.returncode == 0 and foreign.stdout.strip():
    foreign4 = foreign.stdout.strip().split("/")[0]
    assert guest(ON, "ping", "-c", "2", "-W", "3", foreign4).returncode != 0
    print("P5_2_FOREIGN_PREFIX_DENY_PASS=" + foreign4, flush=True)
else:
    print("P5_2_FOREIGN_PREFIX_SKIP=no-incusbr0", flush=True)

# P4.2 populate left a directional Peer grant a→b with exact lease identity.
# Verify the ACL allow matches held leases; unrelated and reverse stay denied.
acl_a = must_run(
    "incus", "network", "acl", "show", identities[A]["acl"], "--project", project
)
peer_allow = (
    "source: " + identities[A]["ipv4"] + "/32" in acl_a
    and "destination: " + identities[B]["ipv4"] + "/32" in acl_a
    and "BoxWeave exact peer" in acl_a
)
assert peer_allow, ("missing exact peer allow on A ACL", acl_a)
assert guest(A, "ping", "-c", "2", "-W", "3", identities[B]["ipv4"]).returncode == 0
print("P5_2_PEER_GRANT_IDENTITY_PASS", flush=True)
assert guest(B, "ping", "-c", "2", "-W", "3", identities[A]["ipv4"]).returncode != 0
print("P5_2_PEER_REVERSE_DENY_PASS", flush=True)
assert guest(A, "ping", "-c", "2", "-W", "3", identities[ON]["ipv4"]).returncode != 0
print("P5_2_PEER_UNRELATED_DENY_PASS", flush=True)

# --- IPv4 anti-spoof: claim peer-b's static address from peer-a -------------
# Cleanup restores peer-a's exact held address only.
cleanup_ip = (
    "ip addr del "
    + identities[B]["ipv4"]
    + "/24 dev eth0 2>/dev/null || true; "
    "ip addr show dev eth0 | grep -q "
    + identities[A]["ipv4"]
    + " || ip addr add "
    + identities[A]["ipv4"]
    + "/24 dev eth0"
)
try:
    add = guest(
        A,
        "sh",
        "-c",
        "ip addr add "
        + identities[B]["ipv4"]
        + "/24 dev eth0 2>/dev/null || true; "
        "ping -c 2 -W 3 -I "
        + identities[B]["ipv4"]
        + " "
        + lan4
        + "; echo PING_RC:$?",
        timeout=60,
    )
    # Either the address add is refused, or egress with the stolen source fails.
    stolen_ok = add.returncode == 0 and "PING_RC:0" in add.stdout
    assert not stolen_ok, ("ipv4 spoof reached LAN", add.stdout, add.stderr)
    print("P5_2_IPV4_SPOOF_DENY_PASS", flush=True)
finally:
    guest(A, "sh", "-c", cleanup_ip, timeout=60)

# Confirm peer-a still holds its lease after the attempt.
live_a = must_run("incus", "list", A, "--project", project, "--format", "csv", "-c", "4")
assert identities[A]["ipv4"] in live_a, live_a
print("P5_2_ADDRESS_HOLD_INTACT_PASS", flush=True)

# --- MAC anti-spoof: try to adopt peer-b's hwaddr inside peer-a -------------
orig_mac = identities[A]["mac"]
victim_mac = identities[B]["mac"]
try:
    mac_try = guest(
        A,
        "sh",
        "-c",
        "ip link set dev eth0 down; "
        "ip link set dev eth0 address "
        + victim_mac
        + "; "
        "ip link set dev eth0 up; "
        "ip -o link show dev eth0; "
        "ping -c 2 -W 3 "
        + lan4
        + "; echo PING_RC:$?",
        timeout=90,
    )
    # Incus mac_filtering should prevent a successful LAN reachability under the
    # foreign MAC (guest may appear to change the local iface view).
    mac_ok = mac_try.returncode == 0 and "PING_RC:0" in mac_try.stdout
    assert not mac_ok, ("mac spoof reached LAN", mac_try.stdout, mac_try.stderr)
    print("P5_2_MAC_SPOOF_DENY_PASS", flush=True)
finally:
    guest(
        A,
        "sh",
        "-c",
        "ip link set dev eth0 down; "
        "ip link set dev eth0 address "
        + orig_mac
        + "; "
        "ip link set dev eth0 up || true",
        timeout=60,
    )
    wait_default_route(A)
    assert guest(A, "ping", "-c", "2", "-W", "3", lan4).returncode == 0
    print("P5_2_MAC_RESTORE_LAN_PASS", flush=True)

# Device config must still advertise the held MAC (not peer-b).
assert device_get(A, "hwaddr").lower() == orig_mac
print("P5_2_MAC_HOLD_INTACT_PASS", flush=True)

print("P5_2_SPOOF_PROTOCOL_PASS", flush=True)
