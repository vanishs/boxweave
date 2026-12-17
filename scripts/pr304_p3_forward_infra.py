#!/usr/bin/env python3
"""PR304 P3.3 Forward + DNS/DHCP/RA infrastructure acceptance.

Requires root, activated topology LAN policy, private token, mcp_testkit.
Creates one disposable Box with loopback TCP/UDP Host forwards.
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

BOX_NAME = "pr304-p33b-fwd"
KEY_PREFIX = "pr304-p33b-"
TCP_HOST, TCP_GUEST = 23191, 19091
UDP_HOST, UDP_GUEST = 23192, 19092
ops: dict[str, str] = {}


def run(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def must_run(*argv: str, timeout: int = 60) -> str:
    result = run(*argv, timeout=timeout)
    assert result.returncode == 0, (argv, result.stdout, result.stderr)
    return result.stdout


def guest(*argv: str, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["incus", "exec", BOX_NAME, "--project", project, "--", *argv],
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def ensure_tcp_echo(port: int) -> None:
    starter = (
        "python3 - <<'PY'\n"
        "import os, socket\n"
        f"port = {port}\n"
        "pid_path = '/tmp/pr304-p33-tcp.pid'\n"
        "if os.path.exists(pid_path):\n"
        "    try:\n"
        "        os.kill(int(open(pid_path).read().strip()), 0)\n"
        "        print('ALREADY', flush=True)\n"
        "        raise SystemExit(0)\n"
        "    except Exception:\n"
        "        pass\n"
        "child = os.fork()\n"
        "if child:\n"
        "    open(pid_path, 'w').write(str(child))\n"
        "    print('STARTED', child, flush=True)\n"
        "    raise SystemExit(0)\n"
        "os.setsid()\n"
        "s = socket.socket()\n"
        "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        "s.bind(('127.0.0.1', port))\n"
        "s.listen(5)\n"
        "while True:\n"
        "    c, _ = s.accept()\n"
        "    try:\n"
        "        c.sendall(c.recv(16))\n"
        "    finally:\n"
        "        c.close()\n"
        "PY"
    )
    assert guest("sh", "-c", starter).returncode == 0
    for _ in range(30):
        r = guest(
            "python3",
            "-c",
            f"import socket;s=socket.socket();s.settimeout(2);s.connect(('127.0.0.1',{port}));"
            f"s.sendall(b'P33');assert s.recv(3)==b'P33'",
        )
        if r.returncode == 0:
            return
        time.sleep(0.5)
    raise AssertionError("tcp echo not ready")


def ensure_udp_echo(port: int) -> None:
    starter = (
        "python3 - <<'PY'\n"
        "import os, socket\n"
        f"port = {port}\n"
        "pid_path = '/tmp/pr304-p33-udp.pid'\n"
        "if os.path.exists(pid_path):\n"
        "    try:\n"
        "        os.kill(int(open(pid_path).read().strip()), 0)\n"
        "        print('ALREADY', flush=True)\n"
        "        raise SystemExit(0)\n"
        "    except Exception:\n"
        "        pass\n"
        "child = os.fork()\n"
        "if child:\n"
        "    open(pid_path, 'w').write(str(child))\n"
        "    print('STARTED', child, flush=True)\n"
        "    raise SystemExit(0)\n"
        "os.setsid()\n"
        "s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
        "s.bind(('127.0.0.1', port))\n"
        "while True:\n"
        "    data, addr = s.recvfrom(64)\n"
        "    s.sendto(data, addr)\n"
        "PY"
    )
    assert guest("sh", "-c", starter).returncode == 0
    for _ in range(30):
        r = guest(
            "python3",
            "-c",
            "import socket;"
            f"s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2);"
            f"s.sendto(b'P33',('127.0.0.1',{port}));d,_=s.recvfrom(16);assert d==b'P33'",
        )
        if r.returncode == 0:
            return
        time.sleep(0.5)
    raise AssertionError("udp echo not ready")


def host_tcp(port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(5)
        s.connect(("127.0.0.1", port))
        s.sendall(b"P33")
        assert s.recv(3) == b"P33"


def host_udp(port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(5)
        s.sendto(b"P33", ("127.0.0.1", port))
        data, _ = s.recvfrom(16)
        assert data == b"P33"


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
                work_ref="pr304-p3-fwd",
                agent_ref="pr304-p3",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        assert not result.get("duplicate"), key
        ops[key] = oid
        print("P33_ORIGINAL=" + key + ":" + oid, flush=True)
        return oid

    def wait(oid: str, seconds: float = 240):
        result = m.poll_operation(oid, seconds=seconds)
        assert result["operation_id"] == oid and result["state"] == "SUCCEEDED", result
        return result

    create = admit(
        "box_create",
        "create-fwd",
        name=BOX_NAME,
        cpu=1,
        memory_mib=512,
        disk_gib=4,
        internet=True,
        start=True,
    )
    result = wait(create, seconds=300)
    box_id = result.get("box_id") or result.get("box_uuid")
    if not box_id:
        for res in result.get("resources", []):
            if res.get("role") == "created" and res.get("type") == "box":
                box_id = res.get("id")
                break
    assert re.fullmatch(r"[0-9a-f-]{36}", str(box_id)), result
    box_id = str(box_id)
    wait(admit("box_wait_ready", "ready-fwd", box_id=box_id), seconds=180)
    print("P33_BOX=" + box_id, flush=True)

    # DHCP: default route via owner-bridge gateway must exist even though ICMP to
    # that host address is topology-denied. Wait briefly for guest networking.
    routes4 = ""
    for _ in range(60):
        r = guest("ip", "-4", "route", "show", "default")
        routes4 = r.stdout + r.stderr
        if r.returncode == 0 and "via " in r.stdout and "dev " in r.stdout:
            break
        time.sleep(1)
    else:
        raise AssertionError(("dhcp default route missing", routes4, guest("ip", "-4", "route").stdout))
    print("P33_DHCP_DEFAULT_ROUTE_PASS", flush=True)

    # DNS must resolve an ordinary name independently of host ICMP.
    dns = None
    for _ in range(30):
        dns = guest("getent", "hosts", "example.com")
        if dns.returncode == 0 and "example.com" in dns.stdout:
            break
        time.sleep(1)
    assert dns is not None and dns.returncode == 0 and "example.com" in dns.stdout, (
        dns.stdout if dns else "",
        dns.stderr if dns else "",
    )
    print("P33_DNS_RESOLVE_PASS", flush=True)

    # IPv6 RA: default route should exist via the NIC.
    routes6 = ""
    for _ in range(60):
        r = guest("ip", "-6", "route", "show", "default")
        routes6 = r.stdout + r.stderr
        if r.returncode == 0 and "default" in r.stdout:
            break
        time.sleep(1)
    else:
        raise AssertionError(("ipv6 default route missing", routes6, guest("ip", "-6", "route").stdout))
    print("P33_IPV6_DEFAULT_ROUTE_PASS", flush=True)

    ensure_tcp_echo(TCP_GUEST)
    ensure_udp_echo(UDP_GUEST)

    tcp = admit(
        "endpoint_forward_create",
        "fwd-tcp",
        box_id=box_id,
        endpoints={
            "listen": {"type": "tcp", "address": "127.0.0.1", "port": TCP_HOST},
            "connect": {"type": "tcp", "port": TCP_GUEST},
        },
    )
    tcp_res = wait(tcp, seconds=120)
    print("P33_FORWARD_TCP_ADMIT_PASS", flush=True)
    host_tcp(TCP_HOST)
    print("P33_FORWARD_TCP_PACKET_PASS", flush=True)

    udp = admit(
        "endpoint_forward_create",
        "fwd-udp",
        box_id=box_id,
        endpoints={
            "listen": {"type": "udp", "address": "127.0.0.1", "port": UDP_HOST},
            "connect": {"type": "udp", "port": UDP_GUEST},
        },
    )
    wait(udp, seconds=120)
    print("P33_FORWARD_UDP_ADMIT_PASS", flush=True)
    host_udp(UDP_HOST)
    print("P33_FORWARD_UDP_PACKET_PASS", flush=True)

    listed = m.call("endpoint_forward_list", {"box_id": box_id}).structured
    forwards = listed.get("forwards") or []
    assert len(forwards) >= 2, listed
    for row in forwards:
        assert row.get("native_verified") is True, row
        assert row.get("state") == "CONFIRMED", row
    print("P33_FORWARD_LIST_VERIFIED_PASS", flush=True)

    # Host metadata still refused from the guest.
    meta = guest(
        "sh",
        "-c",
        "curl -fsS --max-time 5 -o /dev/null http://169.254.169.254/; echo META:$?",
        timeout=30,
    )
    assert "META:0" not in meta.stdout, meta.stdout
    print("P33_METADATA_DENY_PASS", flush=True)

    # Owner-bridge gateway remains a host reject for ordinary ICMP (infra-only).
    gw4 = must_run("incus", "network", "get", bridge, "ipv4.address").strip().split("/")[0]
    neg = guest("ping", "-c", "2", "-W", "3", gw4)
    assert neg.returncode != 0, (neg.stdout, neg.stderr)
    print("P33_GATEWAY_ICMP_DENY_PASS", flush=True)

    tables = must_run("nft", "list", "tables")
    assert "table inet " + installed["table"] in tables, tables
    print("P33_GUARD_TABLE_PRESENT=" + installed["table"], flush=True)
    print("P3_3_FORWARD_INFRA_PASS", flush=True)
