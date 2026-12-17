#!/usr/bin/env bash
# P5.1: fail-closed reconstruct under topology drift, then restore.
# Requires: root, topology-lan-v1 installed, exclusive groups on eth0 +
# owner bridge, Running internet=true Box for packet probes, and
# install.test built from the candidate under test.
# Usage: pr304_p5_topology_drift.sh --exact-product-lab /path/to/install.test
set -euo pipefail
[[ $# -eq 2 && $1 == --exact-product-lab ]]
binary=$(realpath "$2")
[[ -x $binary && $(id -u) == 0 ]]

PROJECT="user-$(id -u boxweave)"
BRIDGE="incusbr-$(id -u boxweave)"
UPLINK=eth0
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
BOX=${BOXWEAVE_PR304_P51_BOX:-pr304-p42-wan-on}
PRE=${BOXWEAVE_PR304_P51_PRE:-/root/pr304-p4/p42-pre-upgrade.json}

[[ -f $JOURNAL ]]
systemctl is-active --quiet boxweave.service
[[ $(incus network get "$BRIDGE" ipv4.nat) == true ]]

# Reviewed exclusive markers must already be present.
python3 - <<PY
import json, subprocess
links = json.loads(subprocess.check_output(["ip", "-j", "-d", "link", "show"]))
got = {x["ifname"]: x["group"] for x in links if x["ifname"] in {"$BRIDGE", "$UPLINK"}}
assert got.get("$BRIDGE") == "31415", got
assert got.get("$UPLINK") == "31416", got
PY

lan4=
if [[ -f $PRE ]]; then
  lan4=$(python3 -c "import json; print(json.load(open('$PRE'))['lan4'])")
else
  lan4=$(ip -4 route show default | awk '/dev '"$UPLINK"'/{print $3; exit}')
fi
[[ -n $lan4 ]]

export BOXWEAVE_PR304_LAN_DRIFT=1
export BOXWEAVE_PR304_LAN_PROJECT="$PROJECT"
export BOXWEAVE_PR304_LAN_BRIDGE="$BRIDGE"
export BOXWEAVE_PR304_LAN_UPLINK="$UPLINK"

phase() {
  export BOXWEAVE_PR304_LAN_DRIFT_PHASE=$1
  "$binary" -test.run '^TestPR304P51NativeTopologyDrift$' -test.v -test.count=1
}

guest_ping() {
  # Returns 0 on success.
  incus exec "$BOX" --project "$PROJECT" -- ping -c 2 -W 3 "$lan4" >/dev/null 2>&1
}

wait_guest_route() {
  for _ in $(seq 1 30); do
    if incus exec "$BOX" --project "$PROJECT" -- ip -4 route show default 2>/dev/null | grep -q default; then
      return 0
    fi
    sleep 2
  done
  return 1
}

wait_guest_route
guest_ping
echo P5_1_BASELINE_LAN_ALLOW_PASS
phase baseline

# --- Uplink group drift: guard requires exclusive group; reconstruct refuses.
ip link set dev "$UPLINK" group default
phase uplink-group-drift
if guest_ping; then
  echo "uplink group drift still allowed LAN" >&2
  exit 1
fi
echo P5_1_UPLINK_GROUP_DRIFT_PACKET_DENY_PASS
ip link set dev "$UPLINK" group 31416
phase uplink-group-restore
wait_guest_route
guest_ping
echo P5_1_UPLINK_GROUP_RESTORE_LAN_ALLOW_PASS

# --- Owner bridge group drift.
ip link set dev "$BRIDGE" group default
phase bridge-group-drift
ip link set dev "$BRIDGE" group 31415
phase bridge-group-restore

# --- Foreign overlapping managed bridge (Incus).
OWNER_CIDR=$(incus network get "$BRIDGE" ipv4.address)
OWNER_IP=${OWNER_CIDR%/*}
# Pick a /25 that overlaps the owner /24 without colliding the gateway host.
OVERLAP_IP=$(python3 - <<PY
ip="$OWNER_IP"
parts=[int(x) for x in ip.split(".")]
# Use .128/25 inside the same /24 when gateway is in the low half.
print(f"{parts[0]}.{parts[1]}.{parts[2]}.129/25")
PY
)
# Incus managed bridge iface name must be ≤15 characters.
FOREIGN=pr304-p51-ovlp
incus network delete "$FOREIGN" --project default >/dev/null 2>&1 || true
incus network create "$FOREIGN" --project default \
  ipv4.address="$OVERLAP_IP" ipv4.nat=false ipv6.address=none
phase foreign-overlap
incus network delete "$FOREIGN" --project default
phase foreign-overlap-clear

# Uplink primary-address mutation is not exercised here: removing the
# nested lab's live uplink address risks stranding the outer Exec path.
# Resolve refusal on Address/Index drift remains covered by
# nativeLANResolveReviewedUplinks unit tests and reconstruct source tests.

echo P5_1_TOPOLOGY_DRIFT_PASS
