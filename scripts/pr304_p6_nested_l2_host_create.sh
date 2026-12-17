#!/usr/bin/env bash
# P6.2: mint token and create L2 nesting host on the L1 controller.
# Usage: pr304_p6_nested_l2_host_create.sh --exact-l1-host
set -euo pipefail
[[ ${1:-} == --exact-l1-host && $# == 1 ]]
[[ $(id -u) == 0 ]]
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH="${SCRIPT_DIR}${PYTHONPATH:+:$PYTHONPATH}"
test -f "$SCRIPT_DIR/mcp_testkit.py"
test -f "$SCRIPT_DIR/pr304_p6_nested_l2_host_create.py"
test -f /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json

tokdir=$(mktemp -d /tmp/pr304-p62-token.XXXXXX)
chmod 700 "$tokdir"
tokfile="$tokdir/token"
cleanup() { rm -rf "$tokdir"; }
trap cleanup EXIT
runuser -u boxweave -- /usr/local/bin/boxweave token-create -project "$PROJECT" -ttl 60m \
  | awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

python3 "$SCRIPT_DIR/pr304_p6_nested_l2_host_create.py" "$tokfile"
echo P6_2_NESTED_L2_HOST_CREATE_WRAPPER_PASS
