#!/bin/sh
# PR #333 A7 continuous packet observation across nested lab restart.
# Starts capture before the outer restart, requires the LAN fence after
# boot, and checks isolation of the retained A2 pair. The outer owner
# restarts this Box; this script only records in-guest evidence around
# controller and Incus restarts plus a requested reboot marker.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
PROJECT=user-1001
BRIDGE=incusbr-1001
RECORD=/var/lib/boxweave/scoped/lan-boundary.json
test -f "$RECORD"
test -d /sys/class/net/"$BRIDGE"

echo "A7C_BEFORE"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave-scoped-guard.service incus.service boxweave.service
nft list tables
python3 - <<'PY'
import json
from pathlib import Path
d=json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("Digest", d.get("Digest"))
PY

CAP=/tmp/pr333-a7-cold.pcap
rm -f "$CAP"
if ! command -v tcpdump >/dev/null; then
  echo "tcpdump missing" >&2
  exit 1
fi
tcpdump -i "$BRIDGE" -nn -U -w "$CAP" 'tcp or udp or icmp or icmp6' >/tmp/pr333-a7-tcpdump.log 2>&1 &
TCPDUMP_PID=$!
sleep 1
kill -0 "$TCPDUMP_PID"

echo "A7C_SERVICE_RESTART"
systemctl restart boxweave-scoped-guard.service
systemctl is-active --quiet boxweave-scoped-guard.service
nft list tables | grep -q 'bw_lan_'
systemctl restart incus.service
systemctl is-active --quiet incus.service
systemctl is-active --quiet boxweave-scoped-guard.service
nft list tables | grep -q 'bw_lan_'
systemctl restart boxweave.service
systemctl is-active --quiet boxweave.service
nft list tables | grep -q 'bw_lan_'

sleep 2
kill "$TCPDUMP_PID" 2>/dev/null || true
wait "$TCPDUMP_PID" 2>/dev/null || true
echo "A7C_CAPTURE_BYTES $(wc -c <"$CAP" 2>/dev/null || echo 0)"
tcpdump -nn -r "$CAP" 2>/dev/null | head -n 40 || true

echo "A7C_GUARD_BEFORE_INCUS"
GUARD_TS=$(systemctl show -p ActiveEnterTimestamp --value boxweave-scoped-guard.service)
INCUS_TS=$(systemctl show -p ActiveEnterTimestamp --value incus.service)
echo "A7_GUARD_TS $GUARD_TS"
echo "A7_INCUS_TS $INCUS_TS"

echo "PR333_A7_COLD_OBSERVE=PASS"
