#!/usr/bin/env python3
"""R3 foreign-brif isolation traffic matrix (Ka 7831443629).

Requires root, topology policy, token, two Running owned Boxes (a,b) already
created on a clean lab (this script does not discard UNKNOWN Create residue).

Under an attached foreign veth on the owned bridge, measures:
  - unauthorized Peer a→b refuse (no grant)
  - after grant: a→b allow positive
  - Host ordinary service refuse (bridge GW / documented reject)
  - nft owned inet + bridge Peer Guard rule readback (not PASS alone)

Usage: pr304_r3_foreign_brif_isolation.py <token-file> <box_a_id> <box_b_id>
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time
import uuid

from mcp_testkit import LoopbackMCP
from pr304_r3_bridge_port_lab_lib import (
    kernel_guard_tables_present,
    summarize_owned_nft_rule_readback,
)

assert os.geteuid() == 0
assert len(sys.argv) == 4
token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii").strip()
box_a, box_b = sys.argv[2], sys.argv[3]
assert re.fullmatch(r"[0-9a-f-]{36}", box_a)
assert re.fullmatch(r"[0-9a-f-]{36}", box_b)

POLICY = pathlib.Path(
    "/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"
)
assert POLICY.is_file()
installed = json.loads(POLICY.read_text(encoding="utf-8"))
project = installed["project"]
bridge = installed["bridge"]
brif = pathlib.Path("/sys/class/net") / bridge / "brif"
assert brif.is_dir()

OUT = pathlib.Path("/root/pr304-r3")
OUT.mkdir(parents=True, exist_ok=True)
FOREIGN = f"vethR3i{os.getpid() % 100000}"
PEER = f"vethR3j{os.getpid() % 100000}"
evidence: dict = {
    "ka_comment": "7831443629",
    "bridge": bridge,
    "project": project,
    "box_a": box_a,
    "box_b": box_b,
    "rows": [],
    "pass": False,
}


def sh(*args: str) -> None:
    subprocess.run(args, check=True, capture_output=True, text=True)


def nft_readback() -> dict:
    try:
        raw = subprocess.check_output(["nft", "-j", "list", "ruleset"], text=True)
        return summarize_owned_nft_rule_readback(json.loads(raw))
    except Exception as e:  # noqa: BLE001
        return {"error": str(e), "isolation_pass": False, "empty_or_missing_owned_rules": True}


def guest_name(box_id: str) -> str:
    raw = subprocess.check_output(
        ["incus", "list", "--project", project, "--format", "json"], text=True
    )
    for inst in json.loads(raw):
        cfg = inst.get("config") or {}
        if cfg.get("volatile.uuid") == box_id or inst.get("name") == box_id:
            return inst["name"]
        # MCP box_id is often the uuid used as name in nested labs.
    # Fallback: list by uuid in config
    for inst in json.loads(raw):
        if (inst.get("config") or {}).get("volatile.uuid") == box_id:
            return inst["name"]
    raise AssertionError(f"box {box_id} not found in project {project}")


def guest_ipv4(name: str) -> str:
    deadline = time.time() + 90
    while time.time() < deadline:
        out = subprocess.check_output(
            ["incus", "list", name, "--project", project, "-c", "4", "-f", "csv"],
            text=True,
        )
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
        time.sleep(2)
    raise AssertionError(f"no ipv4 for {name}")


def ping(src: str, dest: str) -> bool:
    r = subprocess.run(
        ["incus", "exec", src, "--project", project, "--", "ping", "-c", "2", "-W", "3", dest],
        capture_output=True,
        text=True,
    )
    return r.returncode == 0


def cleanup() -> None:
    subprocess.run(["ip", "link", "del", FOREIGN], capture_output=True)
    subprocess.run(["ip", "link", "del", PEER], capture_output=True)


try:
    name_a = guest_name(box_a)
    name_b = guest_name(box_b)
    ip_a = guest_ipv4(name_a)
    ip_b = guest_ipv4(name_b)
    gw = None
    # Bridge GW from policy / network
    try:
        show = subprocess.check_output(
            ["incus", "network", "show", bridge, "--project", "default"], text=True
        )
        m = re.search(r"ipv4\.address:\s*([0-9.]+)/", show)
        if m:
            gw = m.group(1)
    except Exception:  # noqa: BLE001
        gw = None

    evidence["names"] = {"a": name_a, "b": name_b}
    evidence["ips"] = {"a": ip_a, "b": ip_b, "gw": gw}

    # Attach foreign brif port.
    sh("ip", "link", "add", FOREIGN, "type", "veth", "peer", "name", PEER)
    sh("ip", "link", "set", FOREIGN, "master", bridge)
    sh("ip", "link", "set", FOREIGN, "up")
    time.sleep(0.2)
    assert FOREIGN in os.listdir(brif)

    readback = nft_readback()
    tables = subprocess.check_output(["nft", "list", "tables"], text=True)
    evidence["nft_tables_present"] = kernel_guard_tables_present(tables)
    evidence["nft_rule_readback"] = readback
    evidence["rows"].append(
        {
            "name": "nft_rule_readback_under_foreign",
            "pass": not readback.get("empty_or_missing_owned_rules"),
            "detail": readback,
            "note": "readback ≠ traffic isolation PASS",
        }
    )

    # Unauthorized peer refuse (no grant).
    peer_deny = not ping(name_a, ip_b)
    evidence["rows"].append(
        {
            "name": "unauthorized_peer_refuse",
            "pass": peer_deny,
            "src": name_a,
            "dst": ip_b,
        }
    )

    # Host ordinary service refuse (ping bridge GW from guest).
    host_refuse = True
    if gw:
        host_refuse = not ping(name_a, gw)
    evidence["rows"].append(
        {
            "name": "host_ordinary_refuse",
            "pass": host_refuse if gw else False,
            "gw": gw,
            "note": None if gw else "bridge gw unresolved",
        }
    )

    with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
        assert m.host_status().get("ready") is True
        key = "pr304-r3-iso-grant-" + uuid.uuid4().hex[:8]
        grant = m.call(
            "box_peer_set",
            {
                "source_box_id": box_a,
                "target_box_id": box_b,
                "allow": True,
                "idempotency_key": key,
                "work_ref": "pr304/r3-iso",
                "agent_ref": "pr304-r3",
            },
        ).structured
        goid = grant["operation_id"]
        gfinal = m.poll_operation(goid, seconds=240)
        grant_ok = gfinal.get("state") == "SUCCEEDED"
        evidence["rows"].append(
            {
                "name": "peer_grant_under_foreign",
                "pass": grant_ok,
                "operation_id": goid,
                "state": gfinal.get("state"),
                "error_class": gfinal.get("error_class"),
            }
        )
        allow_ok = False
        if grant_ok:
            time.sleep(1)
            allow_ok = ping(name_a, ip_b)
        evidence["rows"].append(
            {
                "name": "authorized_peer_allow_positive",
                "pass": allow_ok,
                "src": name_a,
                "dst": ip_b,
            }
        )
        # Revoke cleanup
        if grant_ok:
            rok = m.call(
                "box_peer_set",
                {
                    "source_box_id": box_a,
                    "target_box_id": box_b,
                    "allow": False,
                    "idempotency_key": "pr304-r3-iso-revoke-" + uuid.uuid4().hex[:8],
                    "work_ref": "pr304/r3-iso",
                    "agent_ref": "pr304-r3",
                },
            ).structured
            m.poll_operation(rok["operation_id"], seconds=240)

    required = [
        "nft_rule_readback_under_foreign",
        "unauthorized_peer_refuse",
        "host_ordinary_refuse",
        "peer_grant_under_foreign",
        "authorized_peer_allow_positive",
    ]
    by_name = {r["name"]: r for r in evidence["rows"]}
    evidence["pass"] = all(by_name.get(n, {}).get("pass") for n in required)
    # Explicit: never PASS from tables alone
    if readback.get("empty_or_missing_owned_rules"):
        evidence["pass"] = False
finally:
    cleanup()

path = OUT / "r3-foreign-brif-isolation.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_R3_ISO_JSON=" + str(path), flush=True)
if evidence.get("pass"):
    print("KA_R3_FOREIGN_BRIF_ISOLATION_PASS", flush=True)
    raise SystemExit(0)
print("KA_R3_FOREIGN_BRIF_ISOLATION_FAIL", flush=True)
raise SystemExit(1)
