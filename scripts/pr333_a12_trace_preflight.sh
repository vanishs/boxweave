#!/bin/sh
# Isolated A12 LAN preflight trace on the f045 lab.
# Enables BOXWEAVE_TRACE_LAN_PREFLIGHT=1 on the scoped lifecycle helper,
# runs one 2-Box warm cycle, records lock/original/ownership microseconds,
# then restores the original unit environment.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
UNIT=boxweave-scoped-lifecycle.service
DROPDIR=/etc/systemd/system/${UNIT}.d
DROP=${DROPDIR}/pr333-a12-trace.conf
test -d /run/systemd/system || true
systemctl is-active --quiet "$UNIT"
/usr/local/bin/boxweave build-info | grep -q 'f04549ad87ab9a6065ba3416348243401d397195'

echo "UNIT_BEFORE"
systemctl cat "$UNIT" | sed -n '1,80p'
systemctl show "$UNIT" -p Environment -p DropInPaths -p ActiveState

restore() {
  rm -f "$DROP"
  rmdir "$DROPDIR" 2>/dev/null || true
  systemctl daemon-reload
  systemctl restart "$UNIT"
  systemctl is-active --quiet "$UNIT"
  echo "UNIT_RESTORED"
  systemctl show "$UNIT" -p Environment -p DropInPaths -p ActiveState
}
trap restore EXIT

mkdir -p "$DROPDIR"
printf '%s\n' '[Service]' 'Environment=BOXWEAVE_TRACE_LAN_PREFLIGHT=1' > "$DROP"
systemctl daemon-reload
systemctl restart "$UNIT"
systemctl is-active --quiet "$UNIT"
echo "UNIT_TRACED"
systemctl show "$UNIT" -p Environment -p DropInPaths -p ActiveState

journalctl -u "$UNIT" --since "1 min ago" --no-pager -o cat >/tmp/pr333-a12-trace-before.log || true
python3 /root/pr333/pr333_a12_timing_cycle.py --exact-installed-lab 2 w1 pr333-a12f f2trace
sleep 1
echo "TRACE_LINES"
journalctl -u "$UNIT" --since "3 min ago" --no-pager -o cat | grep 'lan_preflight ' || true
echo "PR333_A12_TRACE=RECORDED"
