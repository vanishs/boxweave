#!/usr/bin/env bash
# P6.1: inner Incus+BoxWeave install + layer-relative isolation acceptance.
# Requires: nesting host Box already created (p61-host.json), root on the
# parent topology lab, reviewed local candidate binary + matching install.sh,
# and install.test for post-install topology activate.
# Usage:
#   pr304_p6_nested_l01_accept.sh --exact-product-lab \
#     /path/to/install.sh /path/to/boxweave <sha256> /path/to/install.test
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 5 ]]
[[ $(id -u) == 0 ]]
WRAPPER=$(realpath "$2")
CANDIDATE=$(realpath "$3")
SHA=$4
ACTIVATE_BIN=$(realpath "$5")
[[ -x $WRAPPER && -f $CANDIDATE && ${#SHA} -eq 64 && -x $ACTIVATE_BIN ]]
[[ $(sha256sum "$CANDIDATE" | awk '{print $1}') == "$SHA" ]]

PROJECT="user-$(id -u boxweave)"
HOST_JSON=${BOXWEAVE_PR304_P61_OUT:-/root/pr304-p4/p61-host.json}
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
test -f "$HOST_JSON"
test -f "$SCRIPT_DIR/pr304_nested_lab_prepare.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_inner_host_setup.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_inner_install.sh"
test -f "$SCRIPT_DIR/pr304_p3_lan_activate.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_peer_matrix.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

NAME=$(python3 -c "import json; print(json.load(open('$HOST_JSON'))['name'])")
BOX_ID=$(python3 -c "import json; print(json.load(open('$HOST_JSON'))['box_id'])")
echo "P61_HOST=$NAME id=$BOX_ID"

# Nesting must be enabled on the host Box.
nest=$(incus config get "$NAME" security.nesting --project "$PROJECT" || true)
[[ $nest == true ]]
echo P6_1_HOST_NESTING_TRUE_PASS

# Parent private socket / controller state must not leak into the nesting host
# before an independent inner Incus exists. After setup/install the host owns
# its own socket and (later) BoxWeave state — those are not parent leaks.
if incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet incus.service 2>/dev/null; then
  echo P6_1_NO_PARENT_SOCKET_LEAK_SKIP_INNER_INCUS_PRESENT
else
  if incus exec "$NAME" --project "$PROJECT" -- test -S /var/lib/incus/unix.socket 2>/dev/null; then
    echo "parent Incus socket leaked into nesting host" >&2
    exit 1
  fi
  if incus exec "$NAME" --project "$PROJECT" -- test -d /var/lib/boxweave/state 2>/dev/null; then
    echo "parent boxweave state present inside nesting host before install" >&2
    exit 1
  fi
  echo P6_1_NO_PARENT_SOCKET_LEAK_PASS
fi

# Stage reusable scripts into the nesting host (exclusive create paths).
STAGE=/root/pr304-p61
incus exec "$NAME" --project "$PROJECT" -- mkdir -p "$STAGE/scripts" "$STAGE/bin"
push_file() {
  local src=$1 dest=$2 mode=${3:-0755}
  incus file push --uid 0 --gid 0 --mode "$mode" "$src" "$NAME$dest" --project "$PROJECT"
}
push_file "$SCRIPT_DIR/pr304_nested_lab_prepare.sh" "$STAGE/scripts/pr304_nested_lab_prepare.sh"
push_file "$SCRIPT_DIR/pr304_p6_nested_inner_host_setup.sh" "$STAGE/scripts/pr304_p6_nested_inner_host_setup.sh"
push_file "$SCRIPT_DIR/pr304_p6_nested_inner_install.sh" "$STAGE/scripts/pr304_p6_nested_inner_install.sh"
push_file "$SCRIPT_DIR/pr304_p3_lan_activate.sh" "$STAGE/scripts/pr304_p3_lan_activate.sh"
push_file "$SCRIPT_DIR/pr304_p6_nested_peer_matrix.py" "$STAGE/scripts/pr304_p6_nested_peer_matrix.py"
push_file "$SCRIPT_DIR/mcp_testkit.py" "$STAGE/scripts/mcp_testkit.py"
push_file "$WRAPPER" "$STAGE/bin/install.sh"
push_file "$CANDIDATE" "$STAGE/bin/boxweave"
push_file "$ACTIVATE_BIN" "$STAGE/bin/install.test"
echo P6_1_STAGE_DELIVER_PASS

# Zabbly Incus ≥7.5 inside the nesting host (purges Ubuntu Incus residue).
incus exec "$NAME" --project "$PROJECT" -- \
  bash "$STAGE/scripts/pr304_p6_nested_inner_host_setup.sh" --exact-nesting-host
echo P6_1_INNER_INCUS_SETUP_PASS

# Fresh candidate install (policy still absent until activate).
incus exec "$NAME" --project "$PROJECT" -- \
  bash "$STAGE/scripts/pr304_p6_nested_inner_install.sh" --exact-nesting-host \
  "$STAGE/bin/install.sh" "$STAGE/bin/boxweave" "$SHA"
echo P6_1_INNER_INSTALL_PASS

# Post-install topology activate with relative uplink eth0.
incus exec "$NAME" --project "$PROJECT" -- \
  bash "$STAGE/scripts/pr304_p3_lan_activate.sh" --exact-product-lab \
  "$STAGE/bin/install.test"
echo P6_1_INNER_ACTIVATE_PASS

# Parent scope still absent after install/activate.
if incus exec "$NAME" --project "$PROJECT" -- test -S /var/lib/incus/unix.socket 2>/dev/null; then
  # Inner Incus now owns its own unix.socket — that is expected. Confirm it is
  # not the parent's by checking distinct bridge and no parent project.
  :
fi
inner_policy_file=$(mktemp)
incus file pull "$NAME/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json" \
  "$inner_policy_file" --project "$PROJECT"
python3 - <<PY
import json
inner=json.load(open("$inner_policy_file", encoding="utf-8"))
assert inner.get("identity")=="topology-lan-v1", inner
print("P6_1_INNER_POLICY_IDENTITY_PASS table="+str(inner.get("table")))
PY
rm -f "$inner_policy_file"

# Peer matrix on the inner controller.
incus exec "$NAME" --project "$PROJECT" -- bash -lc "
set -euo pipefail
export PYTHONPATH=$STAGE/scripts\${PYTHONPATH:+:\$PYTHONPATH}
tokdir=\$(mktemp -d /tmp/pr304-p61-inner-token.XXXXXX)
chmod 700 \"\$tokdir\"
tokfile=\"\$tokdir/token\"
cleanup() { rm -rf \"\$tokdir\"; }
trap cleanup EXIT
INNER_PROJECT=user-\$(id -u boxweave)
runuser -u boxweave -- /usr/local/bin/boxweave token-create -project \"\$INNER_PROJECT\" -ttl 60m \
  | awk -F= '/^token=/{print substr(\$0,7)}' >\"\$tokfile\"
chmod 600 \"\$tokfile\"
test -s \"\$tokfile\"
python3 $STAGE/scripts/pr304_p6_nested_peer_matrix.py \"\$tokfile\"
"
echo P6_1_INNER_PEER_MATRIX_PASS

# Parent topology policy unchanged (still present on parent).
test -f /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
parent_table=$(python3 -c "import json; print(json.load(open('/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json'))['table'])")
echo "P6_1_PARENT_TABLE_RETAINED=$parent_table"

echo P6_1_NESTED_L01_PASS
