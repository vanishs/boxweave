#!/bin/sh
# Real MCP Peer grant/revoke timing under current controller Ready mode.
# Usage: pr304_ka_real_peer_timing.sh --exact-product-lab N
set -eu
[ "$#" -eq 2 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
N=$2
case "$N" in
2|8) ;;
*) echo "N must be 2 or 8" >&2; exit 2 ;;
esac
[ "$(id -u)" -eq 0 ]
systemctl is-active --quiet boxweave.service
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_ka_real_peer_timing.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"
PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-ka-realops-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 45m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"
# Reflect live controller C2 env into the evidence flag.
if tr '\0' '\n' </proc/"$(pgrep -f '/usr/local/bin/boxweave serve' | head -1)"/environ | grep -q '^BOXWEAVE_PR304_LAN_C2=1$'; then
	export BOXWEAVE_PR304_LAN_C2=1
fi
export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
python3 "$SCRIPT_DIR/pr304_ka_real_peer_timing.py" "$tokfile" "$N"
echo "KA_REALOPS_SCRIPT_PASS n=$N"
