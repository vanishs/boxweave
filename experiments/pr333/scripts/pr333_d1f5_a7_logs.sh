#!/bin/sh
# Read-only recovery of retained A7 extra-layer AppArmor and ordinary-LAN evidence.
# Does not reinstall Incus, reboot, recreate namespaces, or change confinement.
set -eu

if [ "${1:-}" != "--exact-a7-parent" ]; then
  echo "usage: $0 --exact-a7-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
echo "PARENT_ADDR"
ip -br addr
echo "PARENT_NETNS"
ip netns list || true
echo "PARENT_S25"
ip link show s25s6host 2>/dev/null || echo "s25s6host absent"
echo "PARENT_WORKDIR"
ls -la /root/pr333/a7-ordinary-lan /root/pr333/a7-offline 2>/dev/null || true
if [ -f /root/pr333/a7-ordinary-lan/simwan6.json ]; then
  echo "SIMWAN_MARKER"
  cat /root/pr333/a7-ordinary-lan/simwan6.json
fi

CHILD=pr333-a7-child
echo "CHILD_CSV"
incus list "$CHILD" --project user-1001 --format csv -c ns46t
echo "CHILD_LOGS"
incus exec "$CHILD" --project user-1001 -- bash -lc '
  set +e
  echo PROFILE; cat /proc/1/attr/current
  echo APPARMOR_PARSER; command -v apparmor_parser; apparmor_parser --version
  echo INCUS_INFO; incus info
  echo NETWORK_LIST; incus network list
  echo NETWORK_SHOW; incus network show incusbr0
  echo STORAGE; incus storage list
  echo ADDR; ip -br addr
  echo JOURNAL_ALL
  journalctl -b --no-pager | grep -Ei "apparmor_parser|Access denied|incus admin|incusd" | tail -n 80
  echo SYSLOG
  ls -l /var/log /var/log/incus /root 2>/dev/null
  grep -R -n -E "apparmor_parser|Access denied|exit status 243|incus admin init" /var/log /root /tmp 2>/dev/null | tail -n 80
  echo DMESG
  dmesg 2>&1 | tail -n 40
'
echo "OFFLINE_PARENT"
ls -la /root/pr333/a7-offline 2>/dev/null || true
grep -R -n -E "apparmor_parser|Access denied|243|incus admin" /root/pr333/a7-offline /root/pr333/*.log /root/pr333/*.txt 2>/dev/null | tail -n 80
echo "PR333_A7_LOGS=DONE"
