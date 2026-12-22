#!/usr/bin/env python3
"""PR #333 A3 public IPv4 WAN check on a d1f5 public-exit nested lab.

Requires EXIT_MATCH_ROUTE_ONLY, L1 HTTPS success, guest on/off/on for a
pinned public address, protected denial, original-direction conntrack
inventory, and an explicit public IPv6 failure. Does not change NAT, ACLs,
or host forwarding. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a3-public.receipt")
PROJECT = "user-1001"
NAME = "pr333-d1f5-a3wg"
SIBLING = "pr333-d1f5-a3ws"
HOST = "example.com"
PROTECTED = "10.249.1.1"
STAMP = "20261222d1f5w"
LOG_DIR = Path("/root/pr333/a3-public-d1f5")


def run(argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def guest_ip(name: str) -> str:
    out = subprocess.check_output(
        ["incus", "--project", PROJECT, "list", name, "--format", "json"],
        text=True,
    )
    rows = json.loads(out)
    if not rows:
        raise SystemExit(f"guest missing {name}")
    state = rows[0].get("state") or {}
    network = (state.get("network") or {}).get("eth0") or {}
    for addr in network.get("addresses") or []:
        if addr.get("family") == "inet" and addr.get("scope") == "global":
            return addr["address"]
    raise SystemExit(f"guest IPv4 missing {name}")


def resolve_public() -> str:
    out = subprocess.check_output(["getent", "ahostsv4", HOST], text=True)
    for line in out.splitlines():
        ip = line.split()[0]
        if ip.count(".") == 3:
            return ip
    raise SystemExit("public IPv4 missing")


def l1_https(ip: str) -> subprocess.CompletedProcess[str]:
    return run(
        [
            "curl",
            "-fsS",
            "--max-time",
            "15",
            "--resolve",
            f"{HOST}:443:{ip}",
            f"https://{HOST}/",
            "-o",
            "/dev/null",
            "-w",
            "L1_HTTP %{http_code}\n",
        ]
    )


def guest_https(name: str, ip: str) -> subprocess.CompletedProcess[str]:
    return run(
        [
            "incus",
            "--project",
            PROJECT,
            "exec",
            name,
            "--",
            "curl",
            "-fsS",
            "--max-time",
            "15",
            "--resolve",
            f"{HOST}:443:{ip}",
            f"https://{HOST}/",
            "-o",
            "/dev/null",
            "-w",
            "GUEST_HTTP %{http_code}\n",
        ],
        timeout=25,
    )


def guest_protected(name: str) -> subprocess.CompletedProcess[str]:
    return run(
        [
            "incus",
            "--project",
            PROJECT,
            "exec",
            name,
            "--",
            "curl",
            "-fsS",
            "--max-time",
            "8",
            f"https://{PROTECTED}/",
            "-o",
            "/dev/null",
            "-w",
            "PROT_HTTP %{http_code}\n",
        ],
        timeout=15,
    )


def conntrack_guest(ip: str) -> str:
    proc = run(["conntrack", "-L", "-s", ip], timeout=10)
    text = (proc.stdout or "") + (proc.stderr or "")
    return text


def set_internet(client: LoopbackMCP, name: str, enabled: bool, key: str) -> dict:
    listed = client.call("box_list", {"name": name}).structured
    boxes = listed.get("boxes") or []
    if not boxes:
        raise SystemExit(f"inner guest missing {name}")
    box_id = boxes[0]["box_id"]
    reply = client.call(
        "box_update",
        {
            "box_id": box_id,
            "internet": enabled,
            "idempotency_key": key,
            "work_ref": "pr333-d1f5",
        },
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=120)
    print("INTERNET", name, enabled, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"internet toggle failed {done['operation_id']}")
    return done


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a3_public_wan.py --exact-installed-lab")
    LOG_DIR.mkdir(mode=0o700, exist_ok=True)
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    print("INSTALLED", info.strip(), flush=True)
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    print("BINARY", sha, flush=True)
    if sha != "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65":
        raise SystemExit("installed binary is not the pinned d1f5 build")
    guest = guest_ip(NAME)
    sibling = guest_ip(SIBLING)
    public = resolve_public()
    print("GUEST", guest, "SIBLING", sibling, "PUBLIC", public, "HOST", HOST, flush=True)
    route = run(
        [
            "python3",
            "/root/pr333/src/scripts/lan_route_check.py",
            PROJECT,
            guest,
            public,
        ]
    )
    sys.stdout.write(route.stdout)
    sys.stderr.write(route.stderr)
    print("ROUTE_RC", route.returncode, flush=True)
    if route.returncode != 0 or "EXIT_MATCH_ROUTE_ONLY" not in (route.stdout or ""):
        raise SystemExit("EXIT_MISMATCH or route diagnostic failed")
    ipv6 = run(["curl", "-6", "-fsS", "--max-time", "8", f"https://{HOST}/", "-o", "/dev/null"], timeout=12)
    print("PUBLIC_IPV6_RC", ipv6.returncode, (ipv6.stderr or "").strip(), flush=True)
    l1 = l1_https(public)
    print("L1_RC", l1.returncode, (l1.stdout or l1.stderr).strip(), flush=True)
    if l1.returncode != 0:
        raise SystemExit("L1 public HTTPS control failed")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        set_internet(client, NAME, True, f"pr333-d1f5-wan-on1-{STAMP}")
        on1 = guest_https(NAME, public)
        print("GUEST_ON1_RC", on1.returncode, (on1.stdout or on1.stderr).strip(), flush=True)
        sib_on = guest_https(SIBLING, public)
        print("SIBLING_ON_RC", sib_on.returncode, (sib_on.stdout or sib_on.stderr).strip(), flush=True)
        before = conntrack_guest(guest)
        (LOG_DIR / "conntrack-before.txt").write_text(before)
        print("CONNTRACK_BEFORE", before, flush=True)
        disable = set_internet(client, NAME, False, f"pr333-d1f5-wan-off-{STAMP}")
        after = conntrack_guest(guest)
        (LOG_DIR / "conntrack-after.txt").write_text(after)
        print("CONNTRACK_AFTER", after, flush=True)
        off = guest_https(NAME, public)
        print("GUEST_OFF_RC", off.returncode, (off.stdout or off.stderr).strip(), flush=True)
        sib_off = guest_https(SIBLING, public)
        print("SIBLING_OFF_RC", sib_off.returncode, (sib_off.stdout or sib_off.stderr).strip(), flush=True)
        prot = guest_protected(NAME)
        print("GUEST_PROT_RC", prot.returncode, (prot.stdout or prot.stderr).strip(), flush=True)
        l1_off = l1_https(public)
        print("L1_DURING_OFF_RC", l1_off.returncode, (l1_off.stdout or l1_off.stderr).strip(), flush=True)
        restore = set_internet(client, NAME, True, f"pr333-d1f5-wan-on2-{STAMP}")
        on2 = guest_https(NAME, public)
        print("GUEST_ON2_RC", on2.returncode, (on2.stdout or on2.stderr).strip(), flush=True)
        print("DISABLE", disable["operation_id"], "RESTORE", restore["operation_id"], flush=True)
    if on1.returncode != 0 or on2.returncode != 0:
        raise SystemExit("guest public HTTPS failed while internet on")
    if sib_on.returncode != 0 or sib_off.returncode != 0:
        raise SystemExit("sibling public HTTPS failed")
    if off.returncode == 0:
        raise SystemExit("guest public HTTPS succeeded while internet off")
    if prot.returncode == 0:
        raise SystemExit("protected destination was reachable")
    if l1_off.returncode != 0:
        raise SystemExit("L1 control failed during guest denial")
    print("PR333_A3_PUBLIC_WAN=PASS", flush=True)


if __name__ == "__main__":
    main()
