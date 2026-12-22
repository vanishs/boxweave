#!/bin/sh
# PR #333 A7 start continuous observer capture for one remaining case.
# Does not overwrite the earlier cold-boot pcap. Leaves tcpdump running.
set -eu

if [ "${1:-}" != "--exact-observer-lab" ] || [ "$#" -ne 3 ]; then
  echo "usage: $0 --exact-observer-lab CASE PEER_IPV4" >&2
  exit 2
fi
CASE=$2
PEER=$3
test "$(id -u)" = 0
command -v tcpdump >/dev/null
case "$CASE" in
  service-restart|lost-receipt|changed-handle|replaced-exit|interrupt-activation) ;;
  *) echo "unknown A7 case $CASE" >&2; exit 2 ;;
esac
CAP=/root/pr333/a7-${CASE}.pcap
PIDFILE=/root/pr333/a7-${CASE}.tcpdump.pid
LOG=/root/pr333/a7-${CASE}.tcpdump.log
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "capture already running for $CASE" >&2
  exit 1
fi
rm -f "$CAP" "$PIDFILE" "$LOG"
echo "A7X_BEFORE $(date -u +%Y-%m-%dT%H:%M:%SZ) case=$CASE peer=$PEER"
ip -4 addr show eth0
tcpdump -i eth0 -nn -U -w "$CAP" "host $PEER" >"$LOG" 2>&1 &
echo $! >"$PIDFILE"
sleep 1
kill -0 "$(cat "$PIDFILE")"
echo "A7X_TCPDUMP_PID $(cat "$PIDFILE")"
echo "A7X_CAPTURE_STARTED=PASS case=$CASE peer=$PEER"
