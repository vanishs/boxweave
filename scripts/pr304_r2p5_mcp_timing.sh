#!/bin/sh
# R2-P5 MCP N=2/8 timing on an activated topology-lan-v1 product lab.
# Usage: pr304_r2p5_mcp_timing.sh --exact-product-lab
set -eu
[ "$#" -eq 1 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
[ "$(id -u)" -eq 0 ]

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_r2p5_mcp_timing.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
systemctl is-active --quiet boxweave.service

OUT=/root/pr304-r2p5
mkdir -p "$OUT"

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-r2p5-timing-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 90m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}

python3 "$SCRIPT_DIR/pr304_r2p5_mcp_timing.py" "$tokfile" 2 5
python3 "$SCRIPT_DIR/pr304_r2p5_mcp_timing.py" "$tokfile" 8 5

echo "KA_R2P5_MCP_TIMING_SCRIPT_PASS"
