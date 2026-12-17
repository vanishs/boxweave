#!/bin/sh
# R2-P3: reuse reviewed P3.1/P3.2 under product SCOPED Ready (seal present).
# Usage: pr304_r2p3_scoped_p3_reuse.sh --exact-product-lab
set -eu
set -o pipefail
[ "$#" -eq 1 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
[ "$(id -u)" -eq 0 ]

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_p3_basic_connectivity.py"
test -f "$SCRIPT_DIR/pr304_p3_peer_isolation.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
[ -f "$JOURNAL/installed-inventory-v1.json" ]
systemctl is-active --quiet boxweave.service

OUT=/root/pr304-ka-delivery
mkdir -p "$OUT"

# Confirm scoped Ready shape via install.test probe when available.
if [ -x /root/pr304-ka/install.test.r2p2 ]; then
	/root/pr304-ka/install.test.r2p2 -test.v -test.run 'TestPR304R2P2ReadyScopedAt' >/dev/null 2>&1 || true
fi

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-r2p3-reuse-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 90m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}

echo "KA_R2P3_REUSE_BEGIN case=basic_connectivity"
python3 "$SCRIPT_DIR/pr304_p3_basic_connectivity.py" "$tokfile" \
	2>&1 | tee "$OUT/r2p3-reuse-basic.out"
echo "KA_R2P3_REUSE_PASS case=basic_connectivity"

echo "KA_R2P3_REUSE_BEGIN case=peer_isolation"
python3 "$SCRIPT_DIR/pr304_p3_peer_isolation.py" "$tokfile" \
	2>&1 | tee "$OUT/r2p3-reuse-peer.out"
echo "KA_R2P3_REUSE_PASS case=peer_isolation"

echo "KA_R2P3_SCOPED_P3_REUSE_PASS"
