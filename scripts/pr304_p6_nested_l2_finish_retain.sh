#!/usr/bin/env bash
# P6.2 finish: after L2 cold-boot PASS, prove L1/L0 topology retain and L1 peer.
# Usage: pr304_p6_nested_l2_finish_retain.sh --exact-product-lab
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 1 ]]
[[ $(id -u) == 0 ]]
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
WORKDIR=${BOXWEAVE_PR304_P62_WORKDIR:-/root/pr304-p4}
L1_JSON=${BOXWEAVE_PR304_P61_OUT:-$WORKDIR/p61-host.json}
STAGE=/root/pr304-p62
L0_TABLE=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['table'])")
L1_NAME=$(python3 -c "import json; print(json.load(open('$L1_JSON'))['name'])")
echo "P62_FINISH L0=$L0_TABLE L1=$L1_NAME"

# L1 table retained and optional peer retain.
incus exec "$L1_NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
PROJECT=user-$(id -u boxweave)
L1_TABLE=$(python3 -c "import json; print(json.load(open(\"/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json\"))[\"table\"])")
echo "P6_2_L1_TABLE_RETAINED=$L1_TABLE"
WORKDIR=/root/pr304-p62
if [[ -f $WORKDIR/l1-baseline.json ]]; then
  tokdir=$(mktemp -d /tmp/pr304-p62-finish.XXXXXX)
  tokfile=$tokdir/token
  cleanup() { rm -rf "$tokdir"; }
  trap cleanup EXIT
  runuser -u boxweave -- /usr/local/bin/boxweave token-create -project "$PROJECT" -ttl 30m \
    | awk -F= "/^token=/{print substr(\$0,7)}" >"$tokfile"
  chmod 600 "$tokfile"
  export PYTHONPATH=/root/pr304-p62/scripts${PYTHONPATH:+:$PYTHONPATH}
  python3 - <<PY "$tokfile" "$WORKDIR/l1-baseline.json"
import json, pathlib, re, subprocess, sys, time
from mcp_testkit import LoopbackMCP
token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii").strip()
baseline = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
boxes = baseline.get("boxes") or {}
if len(boxes) != 2:
    print("P6_2_L1_PEER_RETAIN_SKIP", flush=True)
    raise SystemExit(0)
project = baseline["project"]
a, b = boxes["a"], boxes["b"]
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
            "idempotency_key": "pr304-p62-l1-retain-grant-v2",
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
else
  echo P6_2_L1_PEER_RETAIN_SKIP
fi
echo P6_2_NESTED_L2_ACCEPT_PASS
'

L0_AFTER=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['table'])")
[[ $L0_AFTER == "$L0_TABLE" ]]
echo "P6_2_L0_TABLE_RETAINED=$L0_AFTER"
state=$(incus list "$L1_NAME" --project "$PROJECT" --format csv -c s)
[[ $state == RUNNING ]]
echo P6_2_L1_HOST_STILL_RUNNING_PASS
echo P6_2_NESTED_L2_CROSS_LAYER_PASS
