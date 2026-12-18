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
test -f "$SCRIPT_DIR/pr304_r3_ready_observe_lib.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]
[ -f "$JOURNAL/installed-inventory-v1.json" ]
systemctl is-active --quiet boxweave.service

OUT=/root/pr304-r3
mkdir -p "$OUT"
# Writable by User=boxweave (MCP) and by root scoped-lifecycle.
OBS_DIR=/var/lib/boxweave/maintenance/pr304-r3-observe
mkdir -p "$OBS_DIR"
chown boxweave:boxweave "$OBS_DIR" 2>/dev/null || true
chmod 0775 "$OBS_DIR"
OBS_LOG=$OBS_DIR/observe-ready-boxweave.jsonl
OBS_LOG_SL=$OBS_DIR/observe-ready-scoped.jsonl
# Symlink under /root/pr304-r3 for evidence collection.
ln -sfn "$OBS_LOG" "$OUT/observe-ready-boxweave.jsonl"
ln -sfn "$OBS_LOG_SL" "$OUT/observe-ready-scoped.jsonl"
# Peer apply/execute planning runs in scoped-lifecycle (root), not MCP User=boxweave.
OBS_LOG_PEER=$OBS_LOG_SL
ENV_DROPIN=/etc/systemd/system/boxweave.service.d/pr304-r3-observe.conf
ENV_DROPIN_SL=/etc/systemd/system/boxweave-scoped-lifecycle.service.d/pr304-r3-observe.conf
mkdir -p "$(dirname "$ENV_DROPIN")" "$(dirname "$ENV_DROPIN_SL")"
cat >"$ENV_DROPIN" <<EOF
[Service]
Environment=BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1
Environment=BOXWEAVE_PR304_LAN_OBSERVE_LOG=$OBS_LOG
Environment=BOXWEAVE_PR304_LAN_OBSERVE_SERVICE=boxweave
EOF
cat >"$ENV_DROPIN_SL" <<EOF
[Service]
Environment=BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1
Environment=BOXWEAVE_PR304_LAN_OBSERVE_LOG=$OBS_LOG_SL
Environment=BOXWEAVE_PR304_LAN_OBSERVE_SERVICE=scoped-lifecycle
EOF
# Peer-planning harness reads the scoped-lifecycle log (apply+execute).
OBS_LOG=$OBS_LOG_PEER
: >"$OBS_LOG"
: >"$OBS_LOG_SL"
chmod 0664 "$OBS_LOG" "$OBS_LOG_SL"
chown boxweave:boxweave "$OBS_LOG" 2>/dev/null || true
# scoped-lifecycle is root; keep its log root-writable.
chown root:root "$OBS_LOG_SL" 2>/dev/null || true
systemctl daemon-reload
systemctl restart boxweave.service boxweave-scoped-lifecycle.service
systemctl is-active boxweave.service boxweave-scoped-lifecycle.service

PROJECT="user-$(id -u boxweave)"
tokdir=$(mktemp -d /tmp/pr304-r3-obs-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token
umask 077

# Wait until loopback MCP accepts initialize+host_status after restart.
ready=0
i=0
while [ "$i" -lt 60 ]; do
	i=$((i + 1))
	if ! systemctl is-active --quiet boxweave.service; then
		sleep 1
		continue
	fi
	: >"$tokfile"
	chmod 600 "$tokfile"
	if ! runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 45m \
		| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"; then
		sleep 1
		continue
	fi
	test -s "$tokfile" || {
		sleep 1
		continue
	}
	export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
	if PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH} python3 - "$tokfile" <<'PY'
import pathlib
import sys

from mcp_testkit import LoopbackMCP

token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii").strip()
with LoopbackMCP(token=token, timeout=10, allow_mutations=True) as m:
    status = m.host_status()
    if status.get("ready") is not True:
        raise SystemExit(2)
PY
	then
		ready=1
		break
	fi
	sleep 1
done
[ "$ready" -eq 1 ]
test -s "$tokfile"
chmod 600 "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
export BOXWEAVE_PR304_LAN_OBSERVE_LOG=$OBS_LOG
python3 "$SCRIPT_DIR/pr304_r3_ready_observe.py" "$tokfile" "$LABEL"
echo "KA_R3_READY_OBSERVE_SCRIPT_PASS label=$LABEL"
