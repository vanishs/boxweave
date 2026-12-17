#!/usr/bin/env bash
# P6.2 parent-lab bootstrap: deliver L2 harness into the existing L1 nesting
# host (pr304-p61b-host), run L2 accept, then verify L0 parent policy retained.
# Usage: pr304_p6_nested_l2_lab_bootstrap.sh --exact-product-lab
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 1 ]]
[[ $(id -u) == 0 ]]
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
WORKDIR=${BOXWEAVE_PR304_P62_WORKDIR:-/root/pr304-p4}
L1_JSON=${BOXWEAVE_PR304_P61_OUT:-$WORKDIR/p61-host.json}
BUILD=${BOXWEAVE_PR304_P61_BUILD:-$WORKDIR/p61-build}
test -f "$L1_JSON"
test -x "$BUILD/install.sh"
test -f "$BUILD/boxweave"
test -x "$BUILD/install.test"
test -f "$SCRIPT_DIR/pr304_p6_nested_l2_accept.sh"
test -f "$SCRIPT_DIR/mcp_testkit.py"

L0_TABLE=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['table'])")
L0_IDENTITY=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['identity'])")
echo "P62_L0_TABLE=$L0_TABLE identity=$L0_IDENTITY"

L1_NAME=$(python3 -c "import json; print(json.load(open('$L1_JSON'))['name'])")
L1_ID=$(python3 -c "import json; print(json.load(open('$L1_JSON'))['box_id'])")
echo "P62_L1_HOST=$L1_NAME id=$L1_ID"
incus list "$L1_NAME" --project "$PROJECT" -c n,s >/dev/null
state=$(incus list "$L1_NAME" --project "$PROJECT" --format csv -c s)
[[ $state == RUNNING ]]

SHA=$(sha256sum "$BUILD/boxweave" | awk '{print $1}')
echo "P62_CANDIDATE_SHA=$SHA"

# Deliver L2 scripts + reuse candidate build into L1 host.
STAGE=/root/pr304-p62
incus exec "$L1_NAME" --project "$PROJECT" -- mkdir -p "$STAGE/scripts" "$STAGE/bin" "$STAGE/build"
push_file() {
  local src=$1 dest=$2 mode=${3:-0755}
  incus file push --uid 0 --gid 0 --mode "$mode" "$src" "$L1_NAME$dest" --project "$PROJECT"
}
for f in \
  pr304_nested_lab_prepare.sh \
  pr304_p6_nested_inner_host_setup.sh \
  pr304_p6_nested_inner_install.sh \
  pr304_p3_lan_activate.sh \
  pr304_p6_nested_l2_host_create.py \
  pr304_p6_nested_l2_host_create.sh \
  pr304_p6_nested_l2_peer_matrix.py \
  pr304_p6_nested_l2_accept.sh \
  mcp_testkit.py
do
  push_file "$SCRIPT_DIR/$f" "$STAGE/scripts/$f"
done
push_file "$BUILD/install.sh" "$STAGE/build/install.sh"
push_file "$BUILD/boxweave" "$STAGE/build/boxweave"
push_file "$BUILD/install.test" "$STAGE/build/install.test"
echo P6_2_L1_STAGE_DELIVER_PASS

# Full L2 accept inside L1.
incus exec "$L1_NAME" --project "$PROJECT" -- \
  bash "$STAGE/scripts/pr304_p6_nested_l2_accept.sh" --exact-l1-host \
  "$STAGE/build/install.sh" "$STAGE/build/boxweave" "$SHA" "$STAGE/build/install.test"
echo P6_2_INNER_ACCEPT_PASS

# L0 parent topology policy unchanged.
L0_AFTER=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['table'])")
[[ $L0_AFTER == "$L0_TABLE" ]]
echo "P6_2_L0_TABLE_RETAINED=$L0_AFTER"

# L1 host still RUNNING after L2 stop/start of its child.
state=$(incus list "$L1_NAME" --project "$PROJECT" --format csv -c s)
[[ $state == RUNNING ]]
echo P6_2_L1_HOST_STILL_RUNNING_PASS

echo P6_2_NESTED_L2_CROSS_LAYER_PASS
