#!/usr/bin/env bash
# P4.2: issue a short-lived token and populate v1.7.1 for upgrade acceptance.
# Usage: pr304_p4_v171_populate.sh --exact-product-lab
# Requires mcp_testkit.py beside this script or on PYTHONPATH.
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 1 ]]
[[ $(id -u) == 0 ]]
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH="${SCRIPT_DIR}${PYTHONPATH:+:$PYTHONPATH}"
test -f "$SCRIPT_DIR/mcp_testkit.py"
test -f "$SCRIPT_DIR/pr304_p4_v171_populate.py"
[[ ! -e /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json ]]

tokdir=$(mktemp -d /tmp/pr304-p42-token.XXXXXX)
chmod 700 "$tokdir"
tokfile="$tokdir/token"
# token-create prints id=... expires=... then token=...; keep only the secret.
runuser -u boxweave -- /usr/local/bin/boxweave token-create -project "$PROJECT" -ttl 45m \
  | awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

python3 "$SCRIPT_DIR/pr304_p4_v171_populate.py" "$tokfile"
rm -rf "$tokdir"
echo P4_2_V171_POPULATE_WRAPPER_PASS
