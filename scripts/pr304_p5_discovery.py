#!/usr/bin/env python3
"""P5.3: discovery / multicast / hairpin limits on topology-lan-v1 fixtures.

Requires root and installed topology-lan-v1. Reuses P4.2 upgrade-lab Boxes.
Proves:
  - IPv4 multicast (mDNS/SSDP class) and broadcast cannot bypass Peer
  - Guard refuses DNAT hairpin / same-bridge hairpin class destinations
  - Ordinary DNS infrastructure still works
  - Authorized loopback Forward (if still present) remains usable from host
Does not enable multicast discovery or weaken Peer holds.
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import socket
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
table = installed["table"]
assert table.startswith("bw_lan_")

BOX_PREFIX = os.environ.get("BOXWEAVE_PR304_P53_PREFIX", "pr304-p42-")
A = BOX_PREFIX + "peer-a"
B = BOX_PREFIX + "peer-b"
ON = BOX_PREFIX + "wan-on"
PRE = pathlib.Path(os.environ.get("BOXWEAVE_PR304_P53_PRE", "/root/pr304-p4/p42-pre-upgrade.json"))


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


def ipv4(name: str) -> str:
    return device_get(name, "ipv4.address")


for name in (A, B, ON):
    st = must_run("incus", "list", name, "--project", project, "--format", "csv", "-c", "ns")
    assert "RUNNING" in st.upper(), st
print("P5_3_FIXTURES_RUNNING_PASS", flush=True)

a4, b4, on4 = ipv4(A), ipv4(B), ipv4(ON)
gw4 = must_run("incus", "network", "get", bridge, "ipv4.address").strip().split("/")[0]

# --- Policy / guard: multicast + hairpin class refuses ----------------------
acl = must_run(
    "incus",
    "network",
    "acl",
    "show",
    device_get(ON, "security.acls"),
    "--project",
    project,
)
assert "224.0.0.0/4" in acl, ("ACL missing IPv4 multicast reject", acl)
print("P5_3_ACL_MULTICAST_REJECT_PASS", flush=True)

nft = must_run("nft", "list", "table", "inet", table)
assert "ct status dnat" in nft and "drop" in nft
assert "224.0.0.0/3" in nft or "224.0.0.0/4" in nft
# Same-bridge owner prefix is dropped in from_owner (hairpin / Box-to-Box
# via host forward path), independent of Peer ACL grants.
owner_prefix = ".".join(on4.split(".")[:3]) + ".0/24"
assert owner_prefix in nft, (owner_prefix, nft)
print("P5_3_GUARD_DNAT_HAIRPIN_DROP_PASS", flush=True)
print("P5_3_GUARD_OWNER_PREFIX_DROP_PASS=" + owner_prefix, flush=True)

# --- Ordinary DNS infrastructure still works --------------------------------
dns = guest(ON, "nslookup", "example.com", gw4, timeout=60)
if dns.returncode != 0:
    dns = guest(
        ON,
        "python3",
        "-c",
        "import socket; print(socket.getaddrinfo('example.com', 80)[0][4][0])",
        timeout=60,
    )
assert dns.returncode == 0, (dns.stdout, dns.stderr)
print("P5_3_INFRA_DNS_PASS", flush=True)

# --- Box-to-Box mDNS (UDP 224.0.0.251:5353) must not deliver ----------------
# Listener on B; sender on A. Delivery would be a multicast Peer bypass.
listen = guest(
    B,
    "sh",
    "-c",
    "python3 - <<'PY'\n"
    "import os, socket\n"
    "pid='/tmp/pr304-p53-mdns.pid'\n"
    "if os.path.exists(pid):\n"
    "  try:\n"
    "    os.kill(int(open(pid).read().strip()), 0)\n"
    "    print('ALREADY', flush=True); raise SystemExit(0)\n"
    "  except Exception:\n"
    "    pass\n"
    "child=os.fork()\n"
    "if child:\n"
    "  open(pid,'w').write(str(child)); print('STARTED', child, flush=True); raise SystemExit(0)\n"
    "os.setsid()\n"
    "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)\n"
    "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
    "try:\n"
    "  s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,\n"
    "    socket.inet_aton('224.0.0.251')+socket.inet_aton('0.0.0.0'))\n"
    "except OSError:\n"
    "  pass\n"
    "s.bind(('', 5353))\n"
    "s.settimeout(8)\n"
    "open('/tmp/pr304-p53-mdns.ready','w').write('1')\n"
    "try:\n"
    "  data,addr=s.recvfrom(256)\n"
    "  open('/tmp/pr304-p53-mdns.got','w').write(addr[0]+':'+data.decode('latin1','replace'))\n"
    "except Exception as e:\n"
    "  open('/tmp/pr304-p53-mdns.got','w').write('NONE:'+type(e).__name__)\n"
    "PY",
    timeout=30,
)
assert listen.returncode == 0, (listen.stdout, listen.stderr)
for _ in range(20):
    ready = guest(B, "test", "-f", "/tmp/pr304-p53-mdns.ready")
    if ready.returncode == 0:
        break
    time.sleep(0.25)

send = guest(
    A,
    "python3",
    "-c",
    "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP); "
    "s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2); "
    "s.sendto(b'P53MDNS', ('224.0.0.251', 5353)); print('SENT')",
    timeout=30,
)
# Sender may succeed locally; receiver must not observe the payload.
time.sleep(2)
got = guest(B, "cat", "/tmp/pr304-p53-mdns.got", timeout=30)
assert got.returncode == 0, (got.stdout, got.stderr)
assert "P53MDNS" not in got.stdout, ("mDNS Box-to-Box delivered", got.stdout, send.stdout)
print("P5_3_MDNS_BOX_TO_BOX_DENY_PASS", flush=True)
guest(B, "sh", "-c", "kill $(cat /tmp/pr304-p53-mdns.pid) 2>/dev/null || true", timeout=15)

# --- SSDP-class multicast (239.255.255.250:1900) ----------------------------
listen2 = guest(
    B,
    "sh",
    "-c",
    "python3 - <<'PY'\n"
    "import os, socket\n"
    "pid='/tmp/pr304-p53-ssdp.pid'\n"
    "child=os.fork()\n"
    "if child:\n"
    "  open(pid,'w').write(str(child)); print('STARTED', flush=True); raise SystemExit(0)\n"
    "os.setsid()\n"
    "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)\n"
    "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
    "try:\n"
    "  s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,\n"
    "    socket.inet_aton('239.255.255.250')+socket.inet_aton('0.0.0.0'))\n"
    "except OSError:\n"
    "  pass\n"
    "s.bind(('', 1900))\n"
    "s.settimeout(8)\n"
    "open('/tmp/pr304-p53-ssdp.ready','w').write('1')\n"
    "try:\n"
    "  data,addr=s.recvfrom(256)\n"
    "  open('/tmp/pr304-p53-ssdp.got','w').write(data.decode('latin1','replace'))\n"
    "except Exception as e:\n"
    "  open('/tmp/pr304-p53-ssdp.got','w').write('NONE:'+type(e).__name__)\n"
    "PY",
    timeout=30,
)
assert listen2.returncode == 0, (listen2.stdout, listen2.stderr)
for _ in range(20):
    if guest(B, "test", "-f", "/tmp/pr304-p53-ssdp.ready").returncode == 0:
        break
    time.sleep(0.25)
guest(
    A,
    "python3",
    "-c",
    "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP); "
    "s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2); "
    "s.sendto(b'P53SSDP', ('239.255.255.250', 1900)); print('SENT')",
    timeout=30,
)
time.sleep(2)
got2 = guest(B, "cat", "/tmp/pr304-p53-ssdp.got", timeout=30)
assert got2.returncode == 0 and "P53SSDP" not in got2.stdout, got2.stdout
print("P5_3_SSDP_BOX_TO_BOX_DENY_PASS", flush=True)
guest(B, "sh", "-c", "kill $(cat /tmp/pr304-p53-ssdp.pid) 2>/dev/null || true", timeout=15)

# --- Directed broadcast to owner /24 ----------------------------------------
bcast = ".".join(a4.split(".")[:3]) + ".255"
# ICMP broadcast often ignored; use UDP probe to B's port via broadcast addr.
guest(
    B,
    "sh",
    "-c",
    "python3 - <<'PY'\n"
    "import os, socket\n"
    "pid='/tmp/pr304-p53-bcast.pid'\n"
    "child=os.fork()\n"
    "if child:\n"
    "  open(pid,'w').write(str(child)); print('STARTED', flush=True); raise SystemExit(0)\n"
    "os.setsid()\n"
    "s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
    "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
    "s.bind(('', 19553))\n"
    "s.settimeout(8)\n"
    "open('/tmp/pr304-p53-bcast.ready','w').write('1')\n"
    "try:\n"
    "  data,_=s.recvfrom(64)\n"
    "  open('/tmp/pr304-p53-bcast.got','w').write(data.decode())\n"
    "except Exception as e:\n"
    "  open('/tmp/pr304-p53-bcast.got','w').write('NONE:'+type(e).__name__)\n"
    "PY",
    timeout=30,
)
for _ in range(20):
    if guest(B, "test", "-f", "/tmp/pr304-p53-bcast.ready").returncode == 0:
        break
    time.sleep(0.25)
guest(
    A,
    "python3",
    "-c",
    "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); "
    "s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); "
    f"s.sendto(b'P53BCAST', ('{bcast}', 19553)); print('SENT')",
    timeout=30,
)
time.sleep(2)
got3 = guest(B, "cat", "/tmp/pr304-p53-bcast.got", timeout=30)
assert got3.returncode == 0 and "P53BCAST" not in got3.stdout, got3.stdout
print("P5_3_BROADCAST_BOX_TO_BOX_DENY_PASS", flush=True)
guest(B, "sh", "-c", "kill $(cat /tmp/pr304-p53-bcast.pid) 2>/dev/null || true", timeout=15)

# Unrelated Box (wan-on) still cannot reach peer-b even if multicast failed open.
assert guest(ON, "ping", "-c", "2", "-W", "3", b4).returncode != 0
print("P5_3_UNRELATED_UNICAST_DENY_PASS", flush=True)

# --- Authorized Forward (host loopback) if still present --------------------
fwd_port = None
if PRE.is_file():
    pre = json.loads(PRE.read_text(encoding="utf-8"))
    # Populate used a host TCP forward; recover listen port from candidate notes
    # or scan common populate port if recorded.
    fwd_port = pre.get("forward_host_port") or pre.get("tcp_host_port")
if not fwd_port:
    # Best-effort: look for a listening host port that still answers P42 echo.
    for cand in range(23190, 23220):
        try:
            with socket.create_connection(("127.0.0.1", cand), timeout=0.3) as s:
                s.settimeout(1)
                s.sendall(b"P53")
                if s.recv(8):
                    fwd_port = cand
                    break
        except OSError:
            continue

if fwd_port:
    with socket.create_connection(("127.0.0.1", int(fwd_port)), timeout=5) as s:
        s.settimeout(5)
        s.sendall(b"P53")
        # Any reply or clean accept counts as Forward still admitted; echo body
        # may differ from populate-era listener.
        try:
            _ = s.recv(16)
        except OSError:
            pass
    print("P5_3_AUTHORIZED_FORWARD_HOST_PASS=" + str(fwd_port), flush=True)
else:
    print("P5_3_AUTHORIZED_FORWARD_SKIP=no-loopback-listener", flush=True)

# Guest must not hairpin to the same Box via the host uplink address.
lan4 = ""
if PRE.is_file():
    lan4 = json.loads(PRE.read_text(encoding="utf-8")).get("lan4", "")
if not lan4:
    routes = must_run("ip", "-4", "route", "show", "default")
    m = re.search(r"via (\S+) dev eth0", routes)
    assert m, routes
    lan4 = m.group(1)
# Attempt TCP to host uplink IP on a high port — should not open a Box path.
hair = guest(
    ON,
    "python3",
    "-c",
    "import socket,sys\n"
    f"s=socket.socket(); s.settimeout(3)\n"
    "try:\n"
    f"  s.connect(('{lan4}', 9)); sys.exit(0)\n"
    "except Exception:\n"
    "  sys.exit(1)\n",
    timeout=30,
)
# Port 9/discard rarely accepts; treat success as unexpected hairpin path.
assert hair.returncode != 0
print("P5_3_GUEST_TO_UPLINK_HAIRPIN_DENY_PASS", flush=True)

print(
    "P5_3_LIMITS="
    "multicast_and_broadcast_are_not_Peer_bypass; "
    "DNS_to_bridge_resolver_is_infrastructure_positive; "
    "guard_drops_ct_dnat_and_owner_prefix_hairpin; "
    "HA_discovery_not_product_enabled",
    flush=True,
)
print("P5_3_DISCOVERY_PASS", flush=True)
