#!/bin/sh
# R2-P2: run host-churn scenarios from independent clean baselines.
# Usage: pr304_r2p2_host_churn_matrix.sh --exact-product-lab /path/to/install.test [A|C2|SCOPED]
set -eu
[ "$#" -ge 2 ] && [ "$#" -le 3 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
BIN=$(realpath "$2")
MODE=${3:-SCOPED}
[ -x "$BIN" ]
[ "$(id -u)" -eq 0 ]
case "$MODE" in
A|C2|SCOPED|a|c2|scoped) ;;
*) echo "mode must be A, C2, or SCOPED" >&2; exit 2 ;;
esac
MODE=$(printf '%s' "$MODE" | tr 'a-z' 'A-Z')

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_ka_disproof_host_churn.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
systemctl is-active --quiet boxweave.service

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-r2p2-matrix-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 90m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
export KA_DISPROOF_CLEANUP=1

for scen in foreign addr route combined; do
	echo "KA_R2P2_MATRIX_BEGIN scenario=$scen mode=$MODE"
	KA_DISPROOF_SCENARIO=$scen python3 "$SCRIPT_DIR/pr304_ka_disproof_host_churn.py" \
		"$tokfile" "$BIN" "$MODE"
	echo "KA_R2P2_MATRIX_PASS scenario=$scen mode=$MODE"
done

echo "KA_R2P2_HOST_CHURN_MATRIX_PASS mode=$MODE"
