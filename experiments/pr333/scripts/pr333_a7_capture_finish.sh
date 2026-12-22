#!/bin/sh
# PR #333 A7 finish nested-bridge capture after outer cold boot.
# Stops a surviving tcpdump if present, then records pcap size and a
# bounded packet sample. Missing or truncated capture is reported, not
# treated as isolation proof.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
CAP=/root/pr333/a7-cold.pcap
PIDFILE=/root/pr333/a7-cold.tcpdump.pid
LOG=/root/pr333/a7-cold.tcpdump.log

echo "A7F_UPTIME"
cat /proc/uptime
if [ -f "$PIDFILE" ]; then
  PID=$(cat "$PIDFILE")
  echo "A7F_PIDFILE $PID"
  if kill -0 "$PID" 2>/dev/null; then
    echo "A7F_TCPDUMP_STILL_RUNNING"
    kill "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
  else
    echo "A7F_TCPDUMP_GONE"
  fi
else
  echo "A7F_PIDFILE_MISSING"
fi

if [ -f "$CAP" ]; then
  echo "A7F_CAPTURE_BYTES $(wc -c <"$CAP")"
  tcpdump -nn -r "$CAP" 2>/dev/null | head -n 40 || true
else
  echo "A7F_CAPTURE_MISSING"
fi
if [ -f "$LOG" ]; then
  echo "A7F_TCPDUMP_LOG"
  tail -n 20 "$LOG" || true
fi
echo "PR333_A7_CAPTURE_FINISH=RECORDED"
