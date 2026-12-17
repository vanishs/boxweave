#!/usr/bin/env python3
"""Ka #304 delivery observe: record effective LAN policy after ordinary
install/upgrade, BEFORE any test-only activate/migrate.

Requires root, active boxweave.service, private token file, mcp_testkit.
Creates one disposable internet=true Box, probes WAN + ordinary LAN
(default via uplink), records doctor/journal/nft/ACL evidence, then
deletes the Box.

Usage: pr304_ka_delivery_observe.py <token-file> <label>
  label: fresh-candidate | upgrade-v171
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
assert len(sys.argv) == 3
token_path = pathlib.Path(sys.argv[1])
label = sys.argv[2]
assert re.fullmatch(r"[A-Za-z0-9._-]{1,64}", label)
assert token_path.is_file() and token_path.stat().st_mode & 0o077 == 0
token = token_path.read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

uid = pwd.getpwnam("boxweave").pw_uid
project = "user-" + str(uid)
bridge = "incusbr-" + str(uid)
journal = pathlib.Path(
    "/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1"
)
policy_path = journal / "installed-policy-v1.json"
out_dir = pathlib.Path("/root/pr304-ka-delivery")
out_dir.mkdir(parents=True, exist_ok=True)
out = out_dir / (label + "-observe.json")

BOX_NAME = "pr304-ka-deliv-" + label[:12]
KEY = "pr304-ka-deliv-" + label[:12]


def run(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def must_run(*argv: str, timeout: int = 60) -> str:
    result = run(*argv, timeout=timeout)
    assert result.returncode == 0, (argv, result.stdout, result.stderr)
    return result.stdout


evidence: dict[str, object] = {
    "label": label,
    "project": project,
    "bridge": bridge,
    "policy_present": policy_path.is_file(),
    "markers": [],
}

# --- Durable policy / doctor / nft / groups (pre Box) ---
if policy_path.is_file():
    evidence["policy"] = json.loads(policy_path.read_text(encoding="utf-8"))
    evidence["markers"].append("POLICY_PRESENT")
else:
    evidence["policy"] = None
    evidence["markers"].append("POLICY_ABSENT")

doctor = run("boxweave", "doctor", "--json", timeout=120)
evidence["doctor_exit"] = doctor.returncode
evidence["doctor_stdout"] = doctor.stdout[-8000:]
evidence["doctor_stderr"] = doctor.stderr[-2000:]
lan_egress = None
try:
    doc = json.loads(doctor.stdout)
    lan_egress = (
        ((doc.get("root_policy") or {}).get("lan_egress"))
        if isinstance(doc, dict)
        else None
    )
except json.JSONDecodeError:
    lan_egress = None
evidence["doctor_lan_egress"] = lan_egress

nft = run("nft", "list", "tables", timeout=30)
evidence["nft_tables"] = nft.stdout
bw_lan = [
    line.strip()
    for line in nft.stdout.splitlines()
    if "bw_lan_" in line or "boxweave" in line.lower()
]
evidence["bw_lan_tables"] = bw_lan
evidence["markers"].append("BW_LAN_TABLE_PRESENT" if bw_lan else "BW_LAN_TABLE_ABSENT")

links = json.loads(must_run("ip", "-j", "-d", "link", "show"))
groups = {
    x["ifname"]: x.get("group")
    for x in links
    if x.get("ifname") in (bridge, "eth0")
}
evidence["iface_groups"] = groups

# Ordinary LAN target: default via eth0 (nested lab uplink to L0).
route4 = must_run("ip", "-4", "route", "show", "default")
m4 = re.search(r"default via (\d+\.\d+\.\d+\.\d+) dev eth0\b", route4)
assert m4, route4
lan4 = m4.group(1)
assert run("ping", "-c", "2", "-W", "3", lan4, timeout=20).returncode == 0, lan4
evidence["lan4_fixture"] = lan4
evidence["markers"].append("HOST_LAN4_REACHABLE")

# --- Create internet=true Box and probe ---
with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    # Best-effort cleanup of prior same-name Box.
    page = m.call("box_list", {"name": BOX_NAME, "limit": 5}).structured
    for box in page.get("boxes") or []:
        if not isinstance(box, dict):
            continue
        box_id = box.get("box_id")
        if not box_id:
            continue
        stop = m.call(
            "box_stop",
            {
                "box_id": box_id,
                "idempotency_key": KEY + "-stop-old",
                "work_ref": "pr304/ka-delivery",
                "agent_ref": "pr304-ka",
            },
        ).structured
        m.poll_operation(stop["operation_id"], seconds=180)
        delete = m.call(
            "box_delete",
            {
                "box_id": box_id,
                "idempotency_key": KEY + "-del-old",
                "work_ref": "pr304/ka-delivery",
                "agent_ref": "pr304-ka",
            },
        ).structured
        m.poll_operation(delete["operation_id"], seconds=180)

    created = m.call(
        "box_create",
        {
            "name": BOX_NAME,
            "internet": True,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "idempotency_key": KEY + "-create",
            "work_ref": "pr304/ka-delivery",
            "agent_ref": "pr304-ka",
        },
    ).structured
    op = m.poll_operation(created["operation_id"], seconds=300)
    evidence["create_operation_id"] = created["operation_id"]
    evidence["create_status"] = op.get("status")
    box_id = None
    for res in op.get("resources") or []:
        if isinstance(res, dict) and res.get("type") in ("box", "Box"):
            box_id = res.get("id")
            break
    if not box_id:
        box_id = (op.get("box") or {}).get("box_id")
    assert box_id, op
    evidence["box_id"] = box_id
    evidence["markers"].append("BOX_CREATE_OK")

    # Wait ready when available.
    try:
        ready = m.call(
            "box_wait_ready",
            {
                "box_id": box_id,
                "timeout_seconds": 120,
                "idempotency_key": KEY + "-ready",
                "work_ref": "pr304/ka-delivery",
                "agent_ref": "pr304-ka",
            },
        ).structured
        if ready.get("operation_id"):
            m.poll_operation(ready["operation_id"], seconds=180)
    except Exception as exc:  # noqa: BLE001 — record and continue probes
        evidence["wait_ready_error"] = str(exc)

    # Owned ACL identity hint from Incus description if present.
    acl_show = run(
        "incus", "network", "acl", "show", "bw-" + box_id[:8], "--project", project
    )
    if acl_show.returncode != 0:
        # Fallback: list ACLs and pick the one attached to the instance NIC.
        acl_list = run("incus", "network", "acl", "list", "--project", project, "--format", "csv")
        evidence["acl_list"] = acl_list.stdout
        acl_show = run("incus", "config", "show", BOX_NAME, "--project", project)
    evidence["acl_or_config"] = (acl_show.stdout or "")[:6000]

    def guest(*argv: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
        return run(
            "incus", "exec", BOX_NAME, "--project", project, "--", *argv, timeout=timeout
        )

    # Brief settle for DHCP.
    for _ in range(30):
        st = guest("ip", "-4", "addr", "show", "eth0", timeout=30)
        if st.returncode == 0 and "inet " in st.stdout:
            break
        time.sleep(2)

    lan_probe = guest("ping", "-c", "2", "-W", "3", lan4, timeout=30)
    evidence["guest_lan_ping"] = {
        "exit": lan_probe.returncode,
        "stdout": lan_probe.stdout[-1000:],
        "stderr": lan_probe.stderr[-1000:],
    }
    if lan_probe.returncode == 0:
        evidence["markers"].append("GUEST_LAN_ALLOW")
    else:
        evidence["markers"].append("GUEST_LAN_DENY")

    https_probe = guest(
        "sh",
        "-c",
        "set -e; "
        "if ! command -v curl >/dev/null; then "
        "  if command -v apk >/dev/null; then apk add --no-cache curl >/dev/null; "
        "  elif command -v apt-get >/dev/null; then apt-get update -qq && "
        "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl >/dev/null; "
        "  else exit 97; fi; "
        "fi; "
        "curl -fsS --max-time 15 -o /dev/null https://example.com/; "
        "echo CURL_EXIT:$?",
        timeout=180,
    )
    evidence["guest_https"] = {
        "exit": https_probe.returncode,
        "stdout": https_probe.stdout[-1000:],
        "stderr": https_probe.stderr[-1000:],
    }
    if https_probe.returncode == 0 and "CURL_EXIT:0" in https_probe.stdout:
        evidence["markers"].append("GUEST_WAN_ALLOW")
    else:
        evidence["markers"].append("GUEST_WAN_FAIL")

    # Cleanup disposable Box.
    stop = m.call(
        "box_stop",
        {
            "box_id": box_id,
            "idempotency_key": KEY + "-stop",
            "work_ref": "pr304/ka-delivery",
            "agent_ref": "pr304-ka",
        },
    ).structured
    m.poll_operation(stop["operation_id"], seconds=180)
    delete = m.call(
        "box_delete",
        {
            "box_id": box_id,
            "idempotency_key": KEY + "-del",
            "work_ref": "pr304/ka-delivery",
            "agent_ref": "pr304-ka",
        },
    ).structured
    m.poll_operation(delete["operation_id"], seconds=180)
    evidence["markers"].append("BOX_DELETED")

# Delivery expectation: ordinary path stays legacy until reviewed activate.
if evidence["policy"] is None and "GUEST_LAN_DENY" in evidence["markers"]:
    evidence["delivery_verdict"] = "LEGACY_AFTER_ORDINARY_PATH"
    evidence["markers"].append("DELIVERY_GAP_CONFIRMED")
elif evidence["policy"] is not None and "GUEST_LAN_ALLOW" in evidence["markers"]:
    evidence["delivery_verdict"] = "TOPOLOGY_ACTIVE_UNEXPECTED_ON_ORDINARY_PATH"
    evidence["markers"].append("DELIVERY_UNEXPECTED_TOPOLOGY")
else:
    evidence["delivery_verdict"] = "INCONCLUSIVE"
    evidence["markers"].append("DELIVERY_INCONCLUSIVE")

out.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_DELIVERY_OBSERVE_JSON=" + str(out), flush=True)
print("KA_DELIVERY_VERDICT=" + str(evidence["delivery_verdict"]), flush=True)
for marker in evidence["markers"]:
    print("KA_MARKER=" + marker, flush=True)
print("KA_DELIVERY_OBSERVE_PASS", flush=True)
