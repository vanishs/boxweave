#!/usr/bin/env python3
"""PR #333 A3 ordinary LAN HTTPS and protected negative control.

Runs on a clean installed nested lab. Creates one guest, serves pinned
HTTPS on the nested uplink, and requires an independent host allow plus
guest deny while Internet is on. Ordinary LAN HTTPS is BLOCKED when every
reachable private prefix is a protected outer prefix. Does not print tokens.
"""
from __future__ import annotations

import ipaddress
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a3.receipt")
HELPER = Path("/root/pr333/lan_installed_https.py")
WORKDIR = Path("/root/pr333/a3-https")
NAME = "pr333-a3-lanb"
STAMP = "20261221b"
PORT = 8443
PROTECTED = [
    ipaddress.ip_network("10.249.1.0/24"),
    ipaddress.ip_network("fd42:13bd:c9f1:24a3::/64"),
]


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a3")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    boxes: dict[str, dict] = {}
    cursor = None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for item in page.get("boxes") or page.get("items") or []:
            boxes[item.get("name") or item.get("box_name")] = item
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def guest(client: LoopbackMCP, box: str, argv: list[str], key: str, expected: int = 0) -> dict:
    done = op(client, "box_exec", {"box_id": box, "argv": argv}, key)
    out = client.operation_output(done["operation_id"])
    print(key, "exit", out.get("exit_code"), (out.get("stdout") or "").strip(), flush=True)
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")
    return done


def protected(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    return any(ip in net for net in PROTECTED)


def uplink_addrs() -> tuple[str, str]:
    raw = subprocess.check_output(["ip", "-br", "addr", "show", "eth0"], text=True)
    v4 = v6 = ""
    for item in raw.split():
        if "/" not in item:
            continue
        addr = item.split("/")[0]
        ip = ipaddress.ip_address(addr)
        if ip.version == 4 and not ip.is_loopback:
            v4 = addr
        if ip.version == 6 and ip.is_global:
            v6 = addr
    if not v4:
        raise SystemExit("nested uplink IPv4 missing")
    return v4, v6


def host_private_candidates() -> tuple[list[str], list[str]]:
    raw = subprocess.check_output(["ip", "-br", "addr"], text=True)
    found = []
    host_bridges = []
    for line in raw.splitlines():
        parts = line.split()
        if not parts:
            continue
        iface = parts[0]
        for item in parts[2:]:
            if "/" not in item:
                continue
            addr = item.split("/")[0]
            try:
                ip = ipaddress.ip_address(addr)
            except ValueError:
                continue
            if ip.is_private and not ip.is_loopback and not ip.is_link_local:
                found.append(addr)
                if iface.startswith("incusbr"):
                    host_bridges.append(addr)
    return found, host_bridges


def start_serve(ip: str, cert: Path, key: Path) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, str(HELPER), "serve", ip, "--port", str(PORT), "--cert", str(cert), "--key", str(key)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    pin_line = ""
    deadline = time.time() + 5
    while time.time() < deadline:
        line = proc.stdout.readline() if proc.stdout else ""
        if line.startswith("PIN "):
            pin_line = line.strip()
            break
        if proc.poll() is not None:
            raise SystemExit(f"HTTPS responder exited: {line}")
    if not pin_line:
        proc.kill()
        raise SystemExit("HTTPS responder did not print PIN")
    print("A3_SERVE", ip, pin_line, flush=True)
    return proc


def host_probe(mode: str, ip: str, pin: str) -> None:
    rc = subprocess.call([sys.executable, str(HELPER), mode, ip, "--port", str(PORT), "--pin", pin])
    print("A3_HOST", mode, ip, "rc", rc, flush=True)
    if rc != 0:
        raise SystemExit(f"host {mode} failed for {ip}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a3_ordinary_lan.py --exact-installed-lab")
    if not HELPER.is_file() or not RECEIPT.is_file():
        raise SystemExit("missing HTTPS helper or receipt")
    v4, v6 = uplink_addrs()
    print("A3_UPLINK", v4, v6, flush=True)
    print("A3_HOST_ROUTES4", subprocess.check_output(["ip", "-4", "route"], text=True), flush=True)
    print("A3_HOST_ROUTES6", subprocess.check_output(["ip", "-6", "route"], text=True), flush=True)
    candidates, host_bridges = host_private_candidates()
    print("A3_HOST_PRIVATE", candidates, flush=True)
    print("A3_HOST_BRIDGES", host_bridges, flush=True)
    ordinary = [addr for addr in candidates if not protected(addr) and addr not in host_bridges]
    print("A3_ORDINARY_CANDIDATES", ordinary, flush=True)
    if not protected(v4):
        raise SystemExit("nested uplink IPv4 is unexpectedly unprotected")
    WORKDIR.mkdir(mode=0o700, exist_ok=True)
    cert = WORKDIR / "lab.crt"
    key = WORKDIR / "lab.key"
    if not cert.exists():
        subprocess.check_call(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=lan-lab",
                "-keyout",
                str(key),
                "-out",
                str(cert),
            ]
        )
        os.chmod(key, 0o600)
        os.chmod(cert, 0o600)
    token = token_from_receipt(RECEIPT)
    responder = start_serve(v4, cert, key)
    pin = ""
    try:
        pin = subprocess.check_output(
            ["openssl", "x509", "-in", str(cert), "-outform", "DER"],
        )
        import hashlib

        pin = hashlib.sha256(pin).hexdigest()
        print("A3_PIN", pin, flush=True)
        host_probe("allow", v4, pin)
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            boxes = listed_boxes(client)
            if NAME not in boxes:
                created = op(
                    client,
                    "box_create",
                    {
                        "name": NAME,
                        "cpu": 1,
                        "memory_mib": 512,
                        "disk_gib": 4,
                        "image": "local:boxweave-ubuntu-24.04",
                        "internet": True,
                        "start": True,
                    },
                    f"pr333-a3-create-{STAMP}",
                )
                box_id = created.get("box_uuid") or created.get("box_id")
            else:
                box_id = boxes[NAME].get("box_uuid") or boxes[NAME].get("box_id")
            op(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a3-ready-{STAMP}",
            )
            helper_text = HELPER.read_text()
            op(
                client,
                "box_file_apply",
                {
                    "box_id": box_id,
                    "mode": "create",
                    "path": "/root/lan_installed_https.py",
                    "permissions": 493,
                    "content_text": helper_text,
                },
                f"pr333-a3-guest-helper-{STAMP}",
            )
            op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-internet-on-{STAMP}")
            guest(
                client,
                box_id,
                ["python3", "/root/lan_installed_https.py", "deny", v4, "--port", str(PORT), "--pin", pin],
                f"pr333-a3-guest-deny-on-{STAMP}",
            )
            host_probe("allow", v4, pin)
            op(client, "box_update", {"box_id": box_id, "internet": False}, f"pr333-a3-internet-off-{STAMP}")
            guest(
                client,
                box_id,
                ["python3", "/root/lan_installed_https.py", "deny", v4, "--port", str(PORT), "--pin", pin],
                f"pr333-a3-guest-deny-off-{STAMP}",
            )
            host_probe("allow", v4, pin)
            op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-internet-reon-{STAMP}")
            guest(
                client,
                box_id,
                ["python3", "/root/lan_installed_https.py", "deny", v4, "--port", str(PORT), "--pin", pin],
                f"pr333-a3-guest-deny-reon-{STAMP}",
            )
            host_probe("allow", v4, pin)
    finally:
        responder.terminate()
        try:
            responder.wait(timeout=3)
        except subprocess.TimeoutExpired:
            responder.kill()
    print(
        "PR333_A3_PROTECTED_HTTPS=PASS independent host allow and guest deny on protected uplink",
        flush=True,
    )
    if ordinary:
        print("PR333_A3_ORDINARY_LAN=OPEN candidate", ordinary[0], flush=True)
        raise SystemExit("ordinary LAN candidate exists; HTTPS on/off/on was not executed against it")
    print(
        "PR333_A3_ORDINARY_LAN=BLOCKED nested uplink private prefixes are protected; remaining private addresses are Host bridges; no unprotected LAN HTTPS responder",
        flush=True,
    )


if __name__ == "__main__":
    main()
