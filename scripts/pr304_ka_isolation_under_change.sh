#!/bin/sh
# Ka isolation-under-change wrapper: mint token, run probes under A or C2 Ready.
# Usage: pr304_ka_isolation_under_change.sh --exact-product-lab /path/to/install.test [A|C2]
set -eu
[ "$#" -ge 2 ] && [ "$#" -le 3 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
BIN=$(realpath "$2")
MODE=${3:-C2}
[ -x "$BIN" ]
[ "$(id -u)" -eq 0 ]
case "$MODE" in
A|C2|a|c2) ;;
*) echo "mode must be A or C2" >&2; exit 2 ;;
esac
MODE=$(printf '%s' "$MODE" | tr 'a-z' 'A-Z')

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_ka_isolation_under_change.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
systemctl is-active --quiet boxweave.service

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-ka-isol-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 45m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
python3 "$SCRIPT_DIR/pr304_ka_isolation_under_change.py" "$tokfile" "$BIN" "$MODE"
echo "KA_ISOL_HOST_CHANGE_SCRIPT_PASS mode=$MODE"
