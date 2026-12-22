#!/bin/sh
# PR #333 A7 finish observer capture for one remaining case.
# Records pcap size and a bounded packet sample. Missing capture is
# reported, not treated as isolation proof.
set -eu

if [ "${1:-}" != "--exact-observer-lab" ] || [ "$#" -ne 2 ]; then
  echo "usage: $0 --exact-observer-lab CASE" >&2
  exit 2
fi
CASE=$2
test "$(id -u)" = 0
case "$CASE" in
  service-restart|lost-receipt|changed-handle|replaced-exit|interrupt-activation) ;;
  *) echo "unknown A7 case $CASE" >&2; exit 2 ;;
esac
CAP=/root/pr333/a7-${CASE}.pcap
PIDFILE=/root/pr333/a7-${CASE}.tcpdump.pid
LOG=/root/pr333/a7-${CASE}.tcpdump.log
echo "A7X_FINISH $(date -u +%Y-%m-%dT%H:%M:%SZ) case=$CASE"
if [ -f "$PIDFILE" ]; then
  PID=$(cat "$PIDFILE")
  echo "A7X_PIDFILE $PID"
  if kill -0 "$PID" 2>/dev/null; then
    kill "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
    echo "A7X_TCPDUMP_STOPPED"
  else
    echo "A7X_TCPDUMP_GONE"
  fi
else
  echo "A7X_PIDFILE_MISSING"
fi
if [ -f "$CAP" ]; then
  echo "A7X_CAPTURE_BYTES $(wc -c <"$CAP")"
  sha256sum "$CAP"
  tcpdump -nn -tttt -r "$CAP" 2>/dev/null | head -n 80 || true
else
  echo "A7X_CAPTURE_MISSING"
fi
if [ -f "$LOG" ]; then
  echo "A7X_TCPDUMP_LOG"
  tail -n 20 "$LOG" || true
fi
echo "PR333_A7_CASE_CAPTURE=RECORDED case=$CASE"
