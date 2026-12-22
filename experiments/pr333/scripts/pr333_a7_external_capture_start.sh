#!/bin/sh
# PR #333 A7 start continuous capture on an observer lab outside the
# rebooting packet lab. Leaves tcpdump running. Does not reboot anything.
set -eu

if [ "${1:-}" != "--exact-observer-lab" ] || [ "$#" -ne 2 ]; then
  echo "usage: $0 --exact-observer-lab PEER_IPV4" >&2
  exit 2
fi
PEER=$2
test "$(id -u)" = 0
command -v tcpdump >/dev/null
CAP=/root/pr333/a7-external.pcap
PIDFILE=/root/pr333/a7-external.tcpdump.pid
LOG=/root/pr333/a7-external.tcpdump.log
rm -f "$CAP" "$PIDFILE" "$LOG"
echo "A7X_BEFORE $(date -u +%Y-%m-%dT%H:%M:%SZ)"
ip -4 addr show eth0
tcpdump -i eth0 -nn -U -w "$CAP" "host $PEER" >"$LOG" 2>&1 &
echo $! >"$PIDFILE"
sleep 1
kill -0 "$(cat "$PIDFILE")"
echo "A7X_TCPDUMP_PID $(cat "$PIDFILE")"
echo "A7X_CAPTURE_STARTED=PASS peer=$PEER"
