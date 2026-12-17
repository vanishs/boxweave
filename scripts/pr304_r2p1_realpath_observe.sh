#!/bin/sh
# Enable lab observe env on both units, run real-path B grant/revoke for N=2 and N=8.
# Usage: pr304_r2p1_realpath_observe.sh --exact-product-lab
set -eu
[ "$#" -eq 1 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
[ "$(id -u)" -eq 0 ]

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_r2p1_realpath_observe.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
systemctl is-active --quiet boxweave.service

OBS_DIR=/root/pr304-ka-delivery
mkdir -p "$OBS_DIR"
OBS_LOG=$OBS_DIR/observe-planning-realpath.jsonl
ENV_DROPIN=/etc/systemd/system/boxweave.service.d/pr304-r2p1-observe.conf
ENV_DROPIN_SL=/etc/systemd/system/boxweave-scoped-lifecycle.service.d/pr304-r2p1-observe.conf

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

# P1.2 B counts (1/2/2/1) are defined for full Ready planning capture.
# Temporarily move aside R2-P2 inventory seal if present; restore after.
SEAL=$JOURNAL/installed-inventory-v1.json
SEAL_ASIDE=
if [ -f "$SEAL" ]; then
	SEAL_ASIDE=$SEAL.aside-r2p1-obs
	mv -f "$SEAL" "$SEAL_ASIDE"
	echo "KA_R2P1_OBS_SEAL_ASIDE=$SEAL_ASIDE"
fi
restore_seal() {
	if [ -n "${SEAL_ASIDE:-}" ] && [ -f "$SEAL_ASIDE" ]; then
		mv -f "$SEAL_ASIDE" "$SEAL"
		echo "KA_R2P1_OBS_SEAL_RESTORED=$SEAL"
	fi
}
trap restore_seal EXIT

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-r2p1-obs-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 45m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
test -s "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
export BOXWEAVE_PR304_LAN_OBSERVE_LOG=$OBS_LOG

python3 "$SCRIPT_DIR/pr304_r2p1_realpath_observe.py" "$tokfile" 2
python3 "$SCRIPT_DIR/pr304_r2p1_realpath_observe.py" "$tokfile" 8

echo "KA_R2P1_REALPATH_OBSERVE_SCRIPT_PASS"
