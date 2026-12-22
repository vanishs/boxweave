#!/bin/sh
# PR #333 A7 start persistent nested-bridge capture before outer cold boot.
# Leaves tcpdump running so the outer owner can stop and start this lab.
# Capture bytes on /root survive the nested reboot only if the process is
# killed first; after a hard outer restart the pcap may be truncated and
# postboot isolation remains the packet assertion.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
BRIDGE=incusbr-1001
RECORD=/var/lib/boxweave/scoped/lan-boundary.json
test -f "$RECORD"
test -d /sys/class/net/"$BRIDGE"
command -v tcpdump >/dev/null

CAP=/root/pr333/a7-cold.pcap
PIDFILE=/root/pr333/a7-cold.tcpdump.pid
LOG=/root/pr333/a7-cold.tcpdump.log
rm -f "$CAP" "$PIDFILE"
if [ -f "$PIDFILE" ]; then
  echo "stale pidfile" >&2
  exit 1
fi

echo "A7S_BEFORE"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave-scoped-guard.service incus.service boxweave.service
python3 - <<'PY'
import json
from pathlib import Path
d=json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("Digest", d.get("Digest"))
PY
incus list --project user-1001 --format csv -c n,s,config:boot.autostart
cat /proc/uptime

tcpdump -i "$BRIDGE" -nn -U -w "$CAP" 'tcp or udp or icmp or icmp6' >"$LOG" 2>&1 &
echo $! >"$PIDFILE"
sleep 1
kill -0 "$(cat "$PIDFILE")"
echo "A7S_TCPDUMP_PID $(cat "$PIDFILE")"
echo "A7S_CAPTURE_STARTED=PASS"
