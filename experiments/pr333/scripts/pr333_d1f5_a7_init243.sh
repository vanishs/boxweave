#!/bin/sh
# Read-only harvest of the original A7 extra-layer Incus init failure.
# Does not reinstall, reboot, or change confinement.
set -eu

if [ "${1:-}" != "--exact-a7-parent" ]; then
  echo "usage: $0 --exact-a7-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
CHILD=pr333-a7-child
incus exec "$CHILD" --project user-1001 -- bash -lc '
  set +e
  echo JOURNAL_INIT
  journalctl -b -1 --no-pager 2>/dev/null | grep -Ei "apparmor_parser|Access denied|incus admin|exit status 243|Failed to create|incusbr0|init --auto" | tail -n 80
  echo JOURNAL_BOOT0
  journalctl --list-boots --no-pager
  echo INCUSD_LOG
  cat /var/log/incus/incusd.log
  echo SYSLOG_DEC21
  grep -n -E "apparmor_parser|Access denied|incus admin|243|incusbr0|admin init" /var/log/syslog /var/log/syslog.1 2>/dev/null | grep "2026-12-21" | tail -n 80
  echo NESTED_SETUP
  cat /root/pr333/pr333_nested_host_setup.sh
  echo PROFILE
  cat /proc/1/attr/current
  echo NET
  incus network list
  ip -br addr
'
echo "PR333_A7_INIT243=DONE"
