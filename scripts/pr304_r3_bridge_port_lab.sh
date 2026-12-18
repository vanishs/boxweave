#!/bin/sh
# R3 live lab: owned bridge kernel port membership (foreign / detach / Ready refuse).
# Usage: pr304_r3_bridge_port_lab.sh --exact-product-lab
#
# Proves:
#  1) attaching a foreign veth appears in /sys/class/net/<bridge>/brif
#  2) foreign is outside Incus-owned host ports
#  3) a Ready-hitting mutation (box_create) fails while foreign is attached
#  4) detach restores baseline brif; subsequent create can succeed
#
# Same-name bridge replacement remains OPEN (destructive). No global scans.
set -eu
[ "$#" -eq 1 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
[ "$(id -u)" -eq 0 ]

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
POLICY=$JOURNAL/installed-policy-v1.json
[ -f "$POLICY" ]
BRIDGE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bridge"])' "$POLICY")
PROJECT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["project"])' "$POLICY")
test -n "$BRIDGE"
test -n "$PROJECT"
BRIF=/sys/class/net/$BRIDGE/brif
test -d "$BRIF"
systemctl is-active --quiet boxweave.service boxweave-scoped-lifecycle.service

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/mcp_testkit.py"

OUT=/root/pr304-r3
mkdir -p "$OUT"
EVIDENCE=$OUT/r3-bridge-port-lab.json
# Host veth names must fit ^veth[a-zA-Z0-9_-]{1,11}$
FOREIGN=vethR3f$$
PEER=vethR3p$$

cleanup() {
	ip link del "$FOREIGN" 2>/dev/null || true
	ip link del "$PEER" 2>/dev/null || true
}
trap cleanup EXIT

tokdir=$(mktemp -d /tmp/pr304-r3-brif-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
: >"$tokfile"
chmod 600 "$tokfile"
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 30m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
test -s "$tokfile"
chmod 600 "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
python3 - <<'PY' "$BRIDGE" "$BRIF" "$FOREIGN" "$PEER" "$EVIDENCE" "$PROJECT" "$tokfile"
import json, os, subprocess, sys, time, uuid

bridge, brif, foreign, peer, evidence_path, project, tokfile = sys.argv[1:8]
token = open(tokfile, encoding="ascii").read().strip()

from mcp_testkit import LoopbackMCP, MCPToolError

def sh(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True)

def brif_names():
    return sorted(os.listdir(brif))

baseline = brif_names()
rows = {
    "bridge": bridge,
    "project": project,
    "baseline_brif": baseline,
    "rows": [],
    "same_name_bridge_replace": "OPEN",
}

# Row 1: foreign veth attached to owned bridge.
sh("ip", "link", "add", foreign, "type", "veth", "peer", "name", peer)
sh("ip", "link", "set", foreign, "master", bridge)
sh("ip", "link", "set", foreign, "up")
time.sleep(0.2)
after_foreign = brif_names()
assert foreign in after_foreign, after_foreign
rows["rows"].append({
    "name": "foreign_port_attached",
    "pass": True,
    "brif": after_foreign,
})

# Owned Incus host ports for comparison.
owned = []
try:
    listing = subprocess.check_output(
        ["incus", "list", "--project", project, "-c", "n,s", "--format", "csv"],
        text=True,
    )
except subprocess.CalledProcessError as e:
    listing = ""
    rows["incus_list_error"] = str(e)
for line in listing.splitlines():
    if not line.strip():
        continue
    name = line.split(",", 1)[0]
    try:
        info = subprocess.check_output(
            ["incus", "config", "device", "list", "--project", project, name, "--format", "json"],
            text=True,
        )
        devices = json.loads(info)
    except Exception as e:  # noqa: BLE001
        rows.setdefault("device_errors", []).append({"box": name, "error": str(e)})
        continue
    for _dev, cfg in devices.items():
        if not isinstance(cfg, dict) or cfg.get("type") != "nic":
            continue
        if cfg.get("network") != bridge:
            continue
        host = cfg.get("host_name") or ""
        if host:
            owned.append(host)

owned_set = set(owned)
foreign_extra = [p for p in after_foreign if p not in owned_set]
rows["owned_host_ports_from_incus"] = sorted(owned_set)
rows["foreign_extra_vs_incus"] = foreign_extra
rows["rows"].append({
    "name": "foreign_vs_owned_incus",
    "pass": foreign in foreign_extra,
    "foreign_extra": foreign_extra,
})

# Row 3: Ready-hitting create must refuse while foreign is attached.
create_refused = False
create_detail = {}
with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    assert m.host_status().get("ready") is True
    key = "pr304-r3-brif-create-" + uuid.uuid4().hex[:8]
    try:
        admitted = m.call(
            "box_create",
            {
                "name": "pr304-r3-brif-" + uuid.uuid4().hex[:6],
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "internet": True,
                "start": True,
                "idempotency_key": key,
                "work_ref": "pr304/r3-brif",
                "agent_ref": "pr304-r3",
            },
        ).structured
        oid = admitted["operation_id"]
        final = m.poll_operation(oid, seconds=180)
        create_detail = {
            "operation_id": oid,
            "state": final.get("state"),
            "error_class": final.get("error_class"),
        }
        # Prefer FAILED / non-SUCCEEDED. If SUCCEEDED, Ready did not refuse — FAIL row.
        create_refused = final.get("state") != "SUCCEEDED"
        # Cleanup if unexpectedly succeeded.
        if final.get("state") == "SUCCEEDED":
            box_id = final.get("box_id") or final.get("box_uuid")
            if box_id:
                try:
                    m.poll_operation(
                        m.call(
                            "box_stop",
                            {
                                "box_id": box_id,
                                "idempotency_key": "pr304-r3-brif-stop-" + uuid.uuid4().hex[:8],
                                "work_ref": "pr304/r3-brif",
                                "agent_ref": "pr304-r3",
                            },
                        ).structured["operation_id"],
                        seconds=120,
                    )
                    m.poll_operation(
                        m.call(
                            "box_delete",
                            {
                                "box_id": box_id,
                                "idempotency_key": "pr304-r3-brif-del-" + uuid.uuid4().hex[:8],
                                "work_ref": "pr304/r3-brif",
                                "agent_ref": "pr304-r3",
                            },
                        ).structured["operation_id"],
                        seconds=120,
                    )
                except Exception as e:  # noqa: BLE001
                    create_detail["cleanup_error"] = str(e)
    except MCPToolError as e:
        create_refused = True
        create_detail = {"mcp_tool_error": str(e)}

rows["rows"].append({
    "name": "ready_refuse_with_foreign",
    "pass": create_refused,
    "detail": create_detail,
})

# Detach foreign and confirm baseline restored.
sh("ip", "link", "set", foreign, "nomaster")
sh("ip", "link", "del", foreign)
time.sleep(0.2)
restored = brif_names()
rows["rows"].append({
    "name": "normal_detach_restores",
    "pass": restored == baseline,
    "brif": restored,
    "baseline": baseline,
})

# Control: create after detach should succeed (positive).
control_ok = False
control_detail = {}
try:
    with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
        key = "pr304-r3-brif-ctrl-" + uuid.uuid4().hex[:8]
        admitted = m.call(
            "box_create",
            {
                "name": "pr304-r3-brifok-" + uuid.uuid4().hex[:6],
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "internet": True,
                "start": True,
                "idempotency_key": key,
                "work_ref": "pr304/r3-brif",
                "agent_ref": "pr304-r3",
            },
        ).structured
        oid = admitted["operation_id"]
        final = m.poll_operation(oid, seconds=300)
        control_detail = {
            "operation_id": oid,
            "state": final.get("state"),
            "error_class": final.get("error_class"),
        }
        control_ok = final.get("state") == "SUCCEEDED"
        box_id = final.get("box_id") or final.get("box_uuid")
        if not box_id:
            for res in final.get("resources") or []:
                if res.get("type") == "box":
                    box_id = res.get("id")
                    break
        if box_id:
            try:
                m.poll_operation(
                    m.call(
                        "box_stop",
                        {
                            "box_id": box_id,
                            "idempotency_key": "pr304-r3-brif-cstop-" + uuid.uuid4().hex[:8],
                            "work_ref": "pr304/r3-brif",
                            "agent_ref": "pr304-r3",
                        },
                    ).structured["operation_id"],
                    seconds=120,
                )
                m.poll_operation(
                    m.call(
                        "box_delete",
                        {
                            "box_id": box_id,
                            "idempotency_key": "pr304-r3-brif-cdel-" + uuid.uuid4().hex[:8],
                            "work_ref": "pr304/r3-brif",
                            "agent_ref": "pr304-r3",
                        },
                    ).structured["operation_id"],
                    seconds=120,
                )
            except Exception as e:  # noqa: BLE001
                control_detail["cleanup_error"] = str(e)
except Exception as e:  # noqa: BLE001
    control_detail = {"error": str(e)}
    control_ok = False

rows["rows"].append({
    "name": "create_after_detach_control",
    "pass": control_ok,
    "detail": control_detail,
})

open(evidence_path, "w", encoding="utf-8").write(json.dumps(rows, indent=2, sort_keys=True) + "\n")
print("KA_R3_BRIDGE_PORT_JSON=" + evidence_path)
fails = [r for r in rows["rows"] if not r.get("pass")]
if fails:
    print("KA_R3_BRIDGE_PORT_LAB_FAIL count=" + str(len(fails)))
    for f in fails:
        print("KA_R3_BRIDGE_PORT_FAIL_ROW=" + json.dumps(f, sort_keys=True, default=str))
    raise SystemExit(1)
print("KA_R3_BRIDGE_PORT_LAB_PASS")
PY
