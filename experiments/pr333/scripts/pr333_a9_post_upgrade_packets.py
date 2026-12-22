#!/usr/bin/env python3
"""PR #333 A9 packet checks after a populated conversion.

Requires the six seeded Boxes running on an installed controller.
Looks up Incus instances by name. Proves local responders before denials.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

PROJECT = "user-1001"
SEED = Path("/root/pr333/a9-seed.json")
PORT = 18080
HTTP_SERVER = r"""
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"A9OK")
    def log_message(self, *_args):
        return
HTTPServer(("0.0.0.0", 18080), H).serve_forever()
"""
START = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(HTTP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HTTP = r"""
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1],18080,timeout=3)
    c.request("GET","/"); r=c.getresponse(); body=r.read()
    sys.exit(0 if r.status==200 and body==b"A9OK" else 8)
except OSError:
    sys.exit(7)
"""
WAN = r"""
import http.client,ssl,sys
try:
    c=http.client.HTTPSConnection("example.com", timeout=8, context=ssl.create_default_context())
    c.request("GET","/"); r=c.getresponse(); r.read()
    sys.exit(0 if r.status in (200,301,302) else 8)
except OSError:
    sys.exit(7)
"""
DNS = r"""
import socket,sys
try:
    socket.getaddrinfo("example.com", 443)
except OSError:
    sys.exit(7)
"""
TCP = r"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1], int(sys.argv[2])), timeout=3)
    s.close()
except OSError:
    sys.exit(7)
"""


def incus(*args: str) -> str:
    return subprocess.check_output(["incus", *args, "--project", PROJECT], text=True)


def guest(name: str, code: str, *args: str, expected: int = 0) -> None:
    proc = subprocess.run(
        ["incus", "exec", name, "--project", PROJECT, "--", "python3", "-c", code, *args],
        text=True,
        capture_output=True,
    )
    print(name, args, "exit", proc.returncode, flush=True)
    if proc.returncode != expected:
        raise SystemExit(
            f"{name} guest exit {proc.returncode} expected {expected}: {proc.stderr or proc.stdout}"
        )


def ipv4(name: str) -> str:
    raw = subprocess.check_output(
        ["incus", "list", name, "--project", PROJECT, "--format", "csv", "-c", "4"],
        text=True,
    )
    for part in raw.replace("(", " ").replace(")", " ").split():
        if part.count(".") == 3:
            return part
    raise SystemExit(f"missing ipv4 for {name}: {raw}")


def start_http(name: str) -> None:
    subprocess.check_call(
        ["incus", "exec", name, "--project", PROJECT, "--", "python3", "-c", START]
    )
    time.sleep(0.4)
    guest(name, HTTP, "127.0.0.1")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] not in (
        ["--exact-populated-lan-lab"],
        ["--exact-populated-v171-lab"],
    ):
        raise SystemExit(
            "usage: pr333_a9_post_upgrade_packets.py --exact-populated-lan-lab|--exact-populated-v171-lab"
        )
    mode = sys.argv[1]
    seed = json.loads(SEED.read_text())
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    if mode == "--exact-populated-lan-lab":
        if info.get("lan_protocol") != "scoped-lan-v1":
            raise SystemExit(f"expected LAN candidate, got {info}")
    else:
        if info.get("version") != "1.7.1" or info.get("commit") != "05448a92d4e7e9566dc49215b4142c944ef205e5":
            raise SystemExit(f"expected published v1.7.1, got {info}")

    for name, uuid in seed["boxes"].items():
        cfg = json.loads(incus("list", name, "--format", "json"))
        match = [row for row in cfg if row.get("name") == name]
        if len(match) != 1:
            raise SystemExit(f"missing {name}")
        got = (match[0].get("config") or {}).get("volatile.uuid")
        if got != uuid:
            raise SystemExit(f"UUID mismatch {name}: {got} != {uuid}")
        if match[0].get("status") != "Running":
            raise SystemExit(f"{name} not running")

    for dest in ("pr333-a9-grant-dst", "pr333-a9-rev-dst", "pr333-a9-on"):
        start_http(dest)

    grant_dst = ipv4("pr333-a9-grant-dst")
    rev_dst = ipv4("pr333-a9-rev-dst")
    on_ip = ipv4("pr333-a9-on")
    print("GRANT_DST", grant_dst, "REV_DST", rev_dst, "ON", on_ip, flush=True)

    guest("pr333-a9-grant-src", HTTP, grant_dst)
    guest("pr333-a9-grant-dst", HTTP, ipv4("pr333-a9-grant-src"), expected=7)
    guest("pr333-a9-rev-src", HTTP, rev_dst, expected=7)
    guest("pr333-a9-on", HTTP, on_ip, expected=0)
    guest("pr333-a9-off", HTTP, on_ip, expected=7)
    guest("pr333-a9-on", HTTP, ipv4("pr333-a9-off"), expected=7)

    guest("pr333-a9-on", WAN)
    guest("pr333-a9-on", DNS)
    guest("pr333-a9-off", WAN, expected=7)
    # Native DHCP/DNS remain available as bootstrap while internet is off.
    guest("pr333-a9-off", DNS)
    guest("pr333-a9-on", TCP, "10.249.1.1", "22", expected=7)

    share = subprocess.check_output(
        ["incus", "exec", "pr333-a9-on", "--project", PROJECT, "--", "cat", "/mnt/shares/pr333-a9-share.txt"],
        text=True,
    )
    if share.strip() != "pr333-a9-share":
        raise SystemExit(f"share mismatch {share!r}")

    listen = subprocess.run(["ss", "-lnt"], text=True, capture_output=True, check=True).stdout
    if "127.0.0.1:18171" not in listen:
        raise SystemExit("forward listener 127.0.0.1:18171 missing")
    print("FORWARD_LISTENER=present", flush=True)
    print("MODE", mode, flush=True)
    print("PR333_A9_POST_UPGRADE_PACKETS=PASS", flush=True)


if __name__ == "__main__":
    main()
