#!/usr/bin/env bash
# P6.2: L2 install + Peer + stop/start on an L1 topology controller.
# Requires: root on L1 nesting host, reviewed candidate + install.sh +
# install.test already staged or passed as args.
# Usage:
#   pr304_p6_nested_l2_accept.sh --exact-l1-host \
#     /path/to/install.sh /path/to/boxweave <sha256> /path/to/install.test
set -euo pipefail
[[ ${1:-} == --exact-l1-host && $# == 5 ]]
[[ $(id -u) == 0 ]]
WRAPPER=$(realpath "$2")
CANDIDATE=$(realpath "$3")
SHA=$4
ACTIVATE_BIN=$(realpath "$5")
[[ -x $WRAPPER && -f $CANDIDATE && ${#SHA} -eq 64 && -x $ACTIVATE_BIN ]]
[[ $(sha256sum "$CANDIDATE" | awk '{print $1}') == "$SHA" ]]

PROJECT="user-$(id -u boxweave)"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
WORKDIR=${BOXWEAVE_PR304_P62_WORKDIR:-/root/pr304-p62}
mkdir -p "$WORKDIR"
export BOXWEAVE_PR304_P62_OUT=$WORKDIR/l2-host.json
export BOXWEAVE_PR304_P62_HOST=${BOXWEAVE_PR304_P62_HOST:-pr304-p62-host}
export BOXWEAVE_PR304_P62_KEY_PREFIX=${BOXWEAVE_PR304_P62_KEY_PREFIX:-pr304-p62-}

test -f "$SCRIPT_DIR/pr304_nested_lab_prepare.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_inner_host_setup.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_inner_install.sh"
test -f "$SCRIPT_DIR/pr304_p3_lan_activate.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_l2_host_create.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_l2_peer_matrix.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"
test -f /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json

L1_TABLE=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['table'])")
L1_VERSION=$(/usr/local/bin/boxweave build-info | python3 -c "import sys,json; print(json.load(sys.stdin).get('version',''))")
echo "P62_L1_TABLE=$L1_TABLE version=$L1_VERSION"

# Snapshot L1 Peer boxes if present (from P6.1); grant briefly to prove retain.
export PYTHONPATH="${SCRIPT_DIR}${PYTHONPATH:+:$PYTHONPATH}"
tokdir=$(mktemp -d /tmp/pr304-p62-l1snap.XXXXXX)
chmod 700 "$tokdir"
tokfile="$tokdir/token"
cleanup_tok() { rm -rf "$tokdir"; }
trap cleanup_tok EXIT
runuser -u boxweave -- /usr/local/bin/boxweave token-create -project "$PROJECT" -ttl 60m \
  | awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
python3 - <<'PY' "$tokfile" "$WORKDIR/l1-baseline.json"
import json, pathlib, re, subprocess, sys, time
from mcp_testkit import LoopbackMCP
token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii").strip()
out = pathlib.Path(sys.argv[2])
project = "user-" + str(subprocess.check_output(["id","-u","boxweave"], text=True).strip())

def wait_ip(name, seconds=60):
    deadline = time.time() + seconds
    last = ""
    while time.time() < deadline:
        last = subprocess.check_output(
            ["incus","list",name,"--project",project,"--format","csv","-c","4"],
            text=True,
        ).strip()
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", last)
        if m:
            return m.group(1)
        time.sleep(2)
    raise AssertionError("no ipv4 for " + name + ": " + last)

baseline = {"project": project, "boxes": {}}
with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    for label, name in (("a", "pr304-p61-a"), ("b", "pr304-p61-b")):
        listed = subprocess.check_output(
            ["incus","list",name,"--project",project,"--format","csv","-c","n,s"],
            text=True,
        ).strip()
        if not listed or name not in listed:
            print("P62_L1_PEER_BOX_ABSENT=" + name, flush=True)
            continue
        box_id = subprocess.check_output(
            ["incus","config","get",name,"volatile.uuid","--project",project],
            text=True,
        ).strip()
        assert re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            box_id,
            re.I,
        ), box_id
        ip = wait_ip(name)
        baseline["boxes"][label] = {"name": name, "box_id": box_id, "ipv4": ip}
        print("P62_L1_BOX=" + label + " " + box_id + " " + ip, flush=True)
    if len(baseline["boxes"]) == 2:
        a, b = baseline["boxes"]["a"], baseline["boxes"]["b"]
        grant = m.call(
            "box_peer_set",
            {
                "source_box_id": a["box_id"],
                "target_box_id": b["box_id"],
                "allow": True,
                "idempotency_key": "pr304-p62-l1-baseline-grant",
                "work_ref": "pr304/p62-cross",
                "agent_ref": "pr304-p6",
            },
        ).structured
        m.poll_operation(grant["operation_id"], seconds=180)
        rc = subprocess.call(
            ["incus","exec",a["name"],"--project",project,"--","ping","-c","2","-W","2",b["ipv4"]],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        assert rc == 0, rc
        print("P6_2_L1_PEER_BASELINE_PASS", flush=True)
        # Free L1 memory via native stop before creating the L2 nesting host.
        # Capacity management only — L2 lifecycle still uses MCP stop/start.
        for label in ("a", "b"):
            box = baseline["boxes"][label]
            subprocess.check_call(
                ["incus", "stop", box["name"], "--project", project]
            )
            print("P62_L1_STOPPED=" + label, flush=True)
    else:
        print("P6_2_L1_PEER_BASELINE_SKIP", flush=True)
out.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
print("P62_L1_BASELINE=" + str(out), flush=True)
PY

# Create L2 nesting host on this L1 controller.
bash "$SCRIPT_DIR/pr304_p6_nested_l2_host_create.sh" --exact-l1-host
NAME=$(python3 -c "import json; print(json.load(open('$WORKDIR/l2-host.json'))['name'])")
BOX_ID=$(python3 -c "import json; print(json.load(open('$WORKDIR/l2-host.json'))['box_id'])")
echo "P62_HOST=$NAME id=$BOX_ID"

nest=$(incus config get "$NAME" security.nesting --project "$PROJECT" || true)
[[ $nest == true ]]
echo P6_2_L2_HOST_NESTING_TRUE_PASS

aa=$(incus config get "$NAME" raw.lxc --project "$PROJECT" || true)
echo "P62_L2_RAW_LXC=$aa"
[[ $aa == *'lxc.apparmor.profile = unchanged'* ]]
echo P6_2_L2_HOST_UNCHANGED_PASS

# Stage scripts + candidate into L2 host.
STAGE=/root/pr304-p62
incus exec "$NAME" --project "$PROJECT" -- mkdir -p "$STAGE/scripts" "$STAGE/bin"
push_file() {
  local src=$1 dest=$2 mode=${3:-0755}
  incus file push --uid 0 --gid 0 --mode "$mode" "$src" "$NAME$dest" --project "$PROJECT"
}
push_file "$SCRIPT_DIR/pr304_nested_lab_prepare.sh" "$STAGE/scripts/pr304_nested_lab_prepare.sh"
push_file "$SCRIPT_DIR/pr304_p6_nested_inner_host_setup.sh" "$STAGE/scripts/pr304_p6_nested_inner_host_setup.sh"
push_file "$SCRIPT_DIR/pr304_p6_nested_inner_install.sh" "$STAGE/scripts/pr304_p6_nested_inner_install.sh"
push_file "$SCRIPT_DIR/pr304_p3_lan_activate.sh" "$STAGE/scripts/pr304_p3_lan_activate.sh"
push_file "$SCRIPT_DIR/pr304_p6_nested_l2_peer_matrix.py" "$STAGE/scripts/pr304_p6_nested_l2_peer_matrix.py"
push_file "$SCRIPT_DIR/mcp_testkit.py" "$STAGE/scripts/mcp_testkit.py"
push_file "$WRAPPER" "$STAGE/bin/install.sh"
push_file "$CANDIDATE" "$STAGE/bin/boxweave"
push_file "$ACTIVATE_BIN" "$STAGE/bin/install.test"
echo P6_2_STAGE_DELIVER_PASS

# Zabbly Incus + AppArmor-off inside L2.
incus exec "$NAME" --project "$PROJECT" -- \
  bash "$STAGE/scripts/pr304_p6_nested_inner_host_setup.sh" --exact-nesting-host
echo P6_2_L2_INCUS_SETUP_PASS

# Fresh candidate install on L2.
incus exec "$NAME" --project "$PROJECT" -- \
  bash "$STAGE/scripts/pr304_p6_nested_inner_install.sh" --exact-nesting-host \
  "$STAGE/bin/install.sh" "$STAGE/bin/boxweave" "$SHA"
echo P6_2_L2_INSTALL_PASS

# Topology activate on L2 (relative uplink eth0).
incus exec "$NAME" --project "$PROJECT" -- \
  bash "$STAGE/scripts/pr304_p3_lan_activate.sh" --exact-product-lab \
  "$STAGE/bin/install.test"
echo P6_2_L2_ACTIVATE_PASS

l2_policy=$(mktemp)
incus file pull "$NAME/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json" \
  "$l2_policy" --project "$PROJECT"
python3 - <<PY
import json
l2=json.load(open("$l2_policy", encoding="utf-8"))
assert l2.get("identity")=="topology-lan-v1", l2
print("P6_2_L2_POLICY_IDENTITY_PASS table="+str(l2.get("table")))
# L2 table may match L1 hash when relative uplink inputs collide; layers remain
# independent controllers (separate state/socket). Record both.
print("P62_L1_TABLE_COMPARE=$L1_TABLE")
PY
rm -f "$l2_policy"

# Peer matrix on L2 controller.
incus exec "$NAME" --project "$PROJECT" -- bash -lc "
set -euo pipefail
export PYTHONPATH=$STAGE/scripts\${PYTHONPATH:+:\$PYTHONPATH}
export BOXWEAVE_PR304_P62_PEER_OUT=$STAGE/peer-matrix.json
tokdir=\$(mktemp -d /tmp/pr304-p62-inner-token.XXXXXX)
chmod 700 \"\$tokdir\"
tokfile=\"\$tokdir/token\"
cleanup() { rm -rf \"\$tokdir\"; }
trap cleanup EXIT
INNER_PROJECT=user-\$(id -u boxweave)
runuser -u boxweave -- /usr/local/bin/boxweave token-create -project \"\$INNER_PROJECT\" -ttl 60m \
  | awk -F= '/^token=/{print substr(\$0,7)}' >\"\$tokfile\"
chmod 600 \"\$tokfile\"
test -s \"\$tokfile\"
python3 $STAGE/scripts/pr304_p6_nested_l2_peer_matrix.py \"\$tokfile\"
"
echo P6_2_L2_PEER_MATRIX_PASS

# Stop/start L2 nesting host from L1 MCP; verify controller returns.
python3 - <<'PY' "$tokfile" "$BOX_ID"
import pathlib, re, subprocess, sys, time
from mcp_testkit import LoopbackMCP
token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii").strip()
box_id = sys.argv[2]
assert re.fullmatch(r"[0-9a-f-]{36}", box_id, re.I)
with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    stop = m.call(
        "box_stop",
        {
            "box_id": box_id,
            "idempotency_key": "pr304-p62-stop-host",
            "work_ref": "pr304/p62-lifecycle",
            "agent_ref": "pr304-p6",
        },
    ).structured
    m.poll_operation(stop["operation_id"], seconds=180)
    print("P6_2_L2_HOST_STOP_PASS", flush=True)
    start = m.call(
        "box_start",
        {
            "box_id": box_id,
            "idempotency_key": "pr304-p62-start-host",
            "work_ref": "pr304/p62-lifecycle",
            "agent_ref": "pr304-p6",
        },
    ).structured
    m.poll_operation(start["operation_id"], seconds=300)
    ready = m.call(
        "box_wait_ready",
        {
            "box_id": box_id,
            "idempotency_key": "pr304-p62-wait-restart",
            "work_ref": "pr304/p62-lifecycle",
            "agent_ref": "pr304-p6",
        },
    ).structured
    m.poll_operation(ready["operation_id"], seconds=420)
    print("P6_2_L2_HOST_START_PASS", flush=True)
PY

# After restart, scoped-guard then Incus then boxweave must return. Guard boot
# restores durable LAN plans without dialing Incus (avoids Requires deadlock).
for _ in $(seq 1 90); do
  if incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-guard.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet incus.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-lifecycle.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave.service 2>/dev/null; then
    break
  fi
  sleep 2
done
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-guard.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet incus.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-lifecycle.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave.service
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-fence-plan-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-guard-plan-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-workload-v1.json
echo P6_2_L2_POST_RESTART_CONTROLLER_PASS

# L1 policy unchanged after L2 work + host stop/start.
L1_TABLE_AFTER=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['table'])")
[[ $L1_TABLE_AFTER == "$L1_TABLE" ]]
echo "P6_2_L1_TABLE_RETAINED=$L1_TABLE_AFTER"

# Re-prove L1 peer still works if baseline boxes exist.
if [[ -f $WORKDIR/l1-baseline.json ]]; then
  python3 - <<'PY' "$tokfile" "$WORKDIR/l1-baseline.json"
import json, pathlib, re, subprocess, sys
from mcp_testkit import LoopbackMCP
token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii").strip()
baseline = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
boxes = baseline.get("boxes") or {}
if len(boxes) != 2:
    print("P6_2_L1_PEER_RETAIN_SKIP", flush=True)
    raise SystemExit(0)
project = baseline["project"]
a, b = boxes["a"], boxes["b"]
import time
def wait_ip(name, seconds=90):
    deadline = time.time() + seconds
    last = ""
    while time.time() < deadline:
        last = subprocess.check_output(
            ["incus","list",name,"--project",project,"--format","csv","-c","4"],
            text=True,
        ).strip()
        m_ip = re.search(r"(\d+\.\d+\.\d+\.\d+)", last)
        if m_ip:
            return m_ip.group(1)
        time.sleep(2)
    raise AssertionError("no ipv4 for " + name + ": " + last)
for label, box in (("a", a), ("b", b)):
    subprocess.check_call(["incus", "start", box["name"], "--project", project])
    print("P62_L1_STARTED=" + label, flush=True)
a["ipv4"] = wait_ip(a["name"])
b["ipv4"] = wait_ip(b["name"])
with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    grant = m.call(
        "box_peer_set",
        {
            "source_box_id": a["box_id"],
            "target_box_id": b["box_id"],
            "allow": True,
            "idempotency_key": "pr304-p62-l1-retain-grant",
            "work_ref": "pr304/p62-cross",
            "agent_ref": "pr304-p6",
        },
    ).structured
    m.poll_operation(grant["operation_id"], seconds=180)
    rc = subprocess.call(
        ["incus","exec",a["name"],"--project",project,"--","ping","-c","2","-W","2",b["ipv4"]],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert rc == 0, rc
    print("P6_2_L1_PEER_RETAIN_PASS", flush=True)
PY
fi

echo P6_2_NESTED_L2_ACCEPT_PASS
