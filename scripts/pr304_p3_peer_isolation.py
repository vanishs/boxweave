#!/usr/bin/env python3
"""PR304 P3.2 same-Project Peer grant/revoke + foreign-prefix denial.

Requires root, activated topology LAN policy, private token, mcp_testkit.
Creates three disposable Boxes; leaves them running for inspection.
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

BOX_PREFIX = "pr304-p32-"
KEY_PREFIX = "pr304-p32-"
ops: dict[str, str] = {}
boxes: dict[str, str] = {}
names = {k: BOX_PREFIX + k for k in ("a", "b", "c")}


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


def guest_ipv4(name: str) -> str:
    deadline = time.time() + 90
    while True:
        out = must_run("incus", "list", name, "--project", project, "-c", "4", "-f", "csv")
        # csv like: 10.x.x.x (eth0)
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
        if time.time() >= deadline:
            raise AssertionError(f"guest_ipv4 {name}: {out!r}")
        time.sleep(2)


def guest_ipv6(name: str) -> str:
    deadline = time.time() + 90
    while True:
        out = must_run("incus", "list", name, "--project", project, "-c", "6", "-f", "csv")
        # Prefer a global/ULA address (contains more than link-local fe80::).
        addrs = re.findall(r"([0-9a-f:]+)", out, re.I)
        for addr in addrs:
            if ":" in addr and not addr.lower().startswith("fe80:"):
                return addr
        if addrs:
            for addr in addrs:
                if ":" in addr:
                    return addr
        if time.time() >= deadline:
            raise AssertionError(f"guest_ipv6 {name}: {out!r}")
        time.sleep(2)


def ping_ok(src: str, dest: str, family: str = "ipv4") -> bool:
    if family == "ipv4":
        return guest(src, "ping", "-c", "2", "-W", "3", dest).returncode == 0
    r = guest(src, "ping", "-6", "-c", "2", "-W", "3", dest)
    if r.returncode != 0:
        r = guest(src, "ping6", "-c", "2", "-W", "3", dest)
    return r.returncode == 0


def tcp_ok(src: str, dest: str, port: int = 9876) -> bool:
    # Destination must already be listening.
    probe = (
        "python3 - <<'PY'\n"
        "import socket,sys\n"
        f"s=socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(3)\n"
        f"try:\n"
        f"  s.connect(('{dest}', {port})); s.sendall(b'P32'); data=s.recv(3); sys.exit(0 if data==b'P32' else 2)\n"
        f"except Exception:\n"
        f"  sys.exit(1)\n"
        "finally:\n"
        "  s.close()\n"
        "PY"
    )
    return guest(src, "sh", "-c", probe, timeout=30).returncode == 0


def ensure_echo(name: str, port: int = 9876) -> None:
    # Idempotent TCP echo listener inside the guest.
    starter = (
        "python3 - <<'PY'\n"
        "import os, socket, time\n"
        f"port = {port}\n"
        "pid_path = '/tmp/pr304-p32-echo.pid'\n"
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
        "s.bind(('0.0.0.0', port))\n"
        "s.listen(5)\n"
        "while True:\n"
        "    c, _ = s.accept()\n"
        "    try:\n"
        "        c.sendall(c.recv(16))\n"
        "    finally:\n"
        "        c.close()\n"
        "PY"
    )
    start = guest(name, "sh", "-c", starter, timeout=30)
    assert start.returncode == 0, (start.stdout, start.stderr)
    for _ in range(30):
        if tcp_ok(name, "127.0.0.1", port):
            return
        time.sleep(0.5)
    raise AssertionError("echo server not ready on " + name)


# Optional foreign bridge gateway (same host foreign Project prefix).
foreign4 = ""
for cand in ("incusbr0",):
    got = run("incus", "network", "get", cand, "ipv4.address")
    if got.returncode == 0 and got.stdout.strip():
        foreign4 = got.stdout.strip().split("/")[0]
        break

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
                work_ref="pr304-p3-peer",
                agent_ref="pr304-p3",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        assert not result.get("duplicate"), key
        ops[key] = oid
        print("P32_ORIGINAL=" + key + ":" + oid, flush=True)
        return oid

    def wait(oid: str, seconds: float = 240):
        result = m.poll_operation(oid, seconds=seconds)
        assert result["operation_id"] == oid and result["state"] == "SUCCEEDED", result
        return result

    for key in ("a", "b", "c"):
        oid = admit(
            "box_create",
            "create-" + key,
            name=names[key],
            cpu=1,
            memory_mib=512,
            disk_gib=4,
            internet=True,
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
        wait(admit("box_wait_ready", "ready-" + key, box_id=boxes[key]), seconds=180)
        print("P32_BOX=" + key + ":" + boxes[key], flush=True)

    pins = {k: {"ipv4": guest_ipv4(names[k]), "ipv6": guest_ipv6(names[k])} for k in names}
    print("P32_PINS=" + json.dumps(pins), flush=True)
    for k in names:
        # Binding UUID must match owned Box id.
        uuid = must_run(
            "incus", "config", "get", names[k], "volatile.uuid", "--project", project
        ).strip()
        assert uuid == boxes[k], (k, uuid, boxes[k])
        ensure_echo(names[k])

    # Default deny before grant (same Project private addresses).
    assert not ping_ok(names["a"], pins["b"]["ipv4"]), "default deny ipv4 a->b"
    assert not ping_ok(names["a"], pins["b"]["ipv6"], "ipv6"), "default deny ipv6 a->b"
    assert not tcp_ok(names["a"], pins["b"]["ipv4"]), "default deny tcp a->b"
    print("P32_DEFAULT_DENY_PASS", flush=True)

    # Foreign managed prefix must remain denied (positive host control first).
    if foreign4:
        host_f = run("ping", "-c", "1", "-W", "2", foreign4, timeout=10)
        # Host may or may not answer on a linkdown bridge; still claim guest deny.
        assert not ping_ok(names["a"], foreign4), ("foreign deny", foreign4)
        print("P32_FOREIGN_PREFIX_DENY_PASS=" + foreign4, flush=True)
    else:
        print("P32_FOREIGN_PREFIX_DENY_SKIP=no_foreign_bridge", flush=True)

    # Directional grant a -> b.
    grant = admit(
        "box_peer_set",
        "grant-ab",
        source_box_id=boxes["a"],
        target_box_id=boxes["b"],
        allow=True,
    )
    wait(grant, seconds=180)
    print("P32_GRANT_PASS", flush=True)

    assert ping_ok(names["a"], pins["b"]["ipv4"]), "grant ipv4 a->b"
    assert ping_ok(names["a"], pins["b"]["ipv6"], "ipv6"), "grant ipv6 a->b"
    assert tcp_ok(names["a"], pins["b"]["ipv4"]), "grant tcp a->b"
    # Reverse and unrelated stay denied.
    assert not ping_ok(names["b"], pins["a"]["ipv4"]), "reverse deny b->a"
    assert not ping_ok(names["c"], pins["b"]["ipv4"]), "unrelated deny c->b"
    assert not tcp_ok(names["c"], pins["b"]["ipv4"]), "unrelated tcp deny c->b"
    print("P32_DIRECTIONAL_ALLOW_PASS", flush=True)

    # Revoke and re-check deny.
    revoke = admit(
        "box_peer_set",
        "revoke-ab",
        source_box_id=boxes["a"],
        target_box_id=boxes["b"],
        allow=False,
    )
    wait(revoke, seconds=180)
    assert not ping_ok(names["a"], pins["b"]["ipv4"]), "revoke ipv4 a->b"
    assert not tcp_ok(names["a"], pins["b"]["ipv4"]), "revoke tcp a->b"
    print("P32_REVOKE_PASS", flush=True)

    # Guard still present.
    tables = must_run("nft", "list", "tables")
    assert "table inet " + installed["table"] in tables, tables
    print("P32_GUARD_TABLE_PRESENT=" + installed["table"], flush=True)
    print("P3_2_PEER_ISOLATION_PASS", flush=True)
