#!/bin/sh
# R3 Ready observation: enable observe env, Peer grant/revoke, record deltas.
# Usage: pr304_r3_ready_observe.sh --exact-product-lab <A|B>
set -eu
[ "$#" -eq 2 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
LABEL=$2
[ "$LABEL" = A ] || [ "$LABEL" = B ] || exit 2
[ "$(id -u)" -eq 0 ]

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_r3_ready_observe.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
[ -f "$JOURNAL/installed-inventory-v1.json" ]
systemctl is-active --quiet boxweave.service

OUT=/root/pr304-r3
mkdir -p "$OUT"
OBS_LOG=$OUT/observe-ready.jsonl
ENV_DROPIN=/etc/systemd/system/boxweave.service.d/pr304-r3-observe.conf
ENV_DROPIN_SL=/etc/systemd/system/boxweave-scoped-lifecycle.service.d/pr304-r3-observe.conf
mkdir -p "$(dirname "$ENV_DROPIN")" "$(dirname "$ENV_DROPIN_SL")"
cat >"$ENV_DROPIN" <<EOF
[Service]
Environment=BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1
Environment=BOXWEAVE_PR304_LAN_OBSERVE_LOG=$OBS_LOG
EOF
cp "$ENV_DROPIN" "$ENV_DROPIN_SL"
systemctl daemon-reload
systemctl restart boxweave.service boxweave-scoped-lifecycle.service
systemctl is-active boxweave.service boxweave-scoped-lifecycle.service

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-r3-obs-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 45m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
export BOXWEAVE_PR304_LAN_OBSERVE_LOG=$OBS_LOG
python3 "$SCRIPT_DIR/pr304_r3_ready_observe.py" "$tokfile" "$LABEL"
echo "KA_R3_READY_OBSERVE_SCRIPT_PASS label=$LABEL"
