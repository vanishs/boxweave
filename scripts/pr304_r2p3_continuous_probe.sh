#!/bin/bash
# R2-P3: continuous packet probes under SCOPED Ready during Host churn.
# Usage: pr304_r2p3_continuous_probe.sh --exact-product-lab /path/to/install.test [foreign|addr|route|all]
set -euo pipefail
[ "$#" -ge 2 ] && [ "$#" -le 3 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
BIN=$(realpath "$2")
SCEN=${3:-all}
[ -x "$BIN" ]
[ "$(id -u)" -eq 0 ]
case "$SCEN" in
foreign|addr|route|all) ;;
*) echo "scenario must be foreign|addr|route|all" >&2; exit 2 ;;
esac

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_r2p3_continuous_probe.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"
test -x "$SCRIPT_DIR/pr304_r2p3_scoped_ready_witness.sh"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
[ -f "$JOURNAL/installed-inventory-v1.json" ]
systemctl is-active --quiet boxweave.service

# Affirmative SCOPED Ready + service digest witness before packet matrix.
"$SCRIPT_DIR/pr304_r2p3_scoped_ready_witness.sh" --exact-product-lab "$BIN"

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-r2p3-probe-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 90m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
export KA_R2P3_SCENARIO=$SCEN
python3 "$SCRIPT_DIR/pr304_r2p3_continuous_probe.py" "$tokfile" "$BIN"
echo "KA_R2P3_CONTINUOUS_PROBE_SCRIPT_PASS scenario=$SCEN"
