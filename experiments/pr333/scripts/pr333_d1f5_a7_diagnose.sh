#!/bin/sh
# Read-only A7 extra-layer diagnosis on a retained surviving parent.
# Does not reinstall Incus, reboot, or change confinement.
set -eu

if [ "${1:-}" != "--exact-a7-parent" ]; then
  echo "usage: $0 --exact-a7-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
echo "PARENT_HOST"
hostname
ip -br addr
echo "PARENT_PROFILE"
cat /proc/1/attr/current || true
echo "PARENT_INCUS"
incus version || true
incus list --project user-1001 --format json
echo "PARENT_SERVICES"
systemctl is-active boxweave.service boxweave-scoped-guard.service incus.service || true
echo "ORDINARY_LAN"
ip -4 addr show s25s6host || true
ip netns list || true
ping -c 1 -W 2 192.168.254.2 || true

CHILD=pr333-a7-child
if incus info "$CHILD" --project user-1001 >/dev/null 2>&1; then
  echo "CHILD_INFO"
  incus info "$CHILD" --project user-1001
  echo "CHILD_CONFIG"
  incus config show "$CHILD" --project user-1001 --expanded
  echo "CHILD_STATE"
  incus list "$CHILD" --project user-1001 --format json
  if [ "$(incus list "$CHILD" --project user-1001 --format csv -c s)" = "RUNNING" ]; then
    echo "CHILD_INSIDE"
    incus exec "$CHILD" --project user-1001 -- bash -lc '
      set +e
      echo PROFILE; cat /proc/1/attr/current
      echo APPARMOR; cat /sys/kernel/security/apparmor/profiles 2>/dev/null | head
      echo INCUS_BIN; command -v incus; incus version
      echo INCUS_SOCK; ls -l /var/lib/incus/unix.socket /var/lib/incus/unix.socket.user 2>/dev/null
      echo INCUS_SVC; systemctl is-active incus.service; systemctl is-active incus.socket
      echo BRIDGE; ip -br addr; incus network list 2>/dev/null
      echo JOURNAL; journalctl -u incus.service -n 80 --no-pager
      echo DENIALS; dmesg | grep -i apparmor | tail -n 40
      echo INIT_TRY_READ; ls -l /var/log/incus 2>/dev/null
    '
  else
    echo "CHILD_NOT_RUNNING"
  fi
else
  echo "CHILD_ABSENT"
fi
echo "PR333_A7_DIAGNOSE=DONE"
