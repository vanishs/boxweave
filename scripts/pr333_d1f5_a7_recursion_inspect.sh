#!/bin/sh
# Read-only A7 recursion comparison on the surviving parent.
# Does not reboot, change AppArmor, install, or retry failed init.
set -eu

if [ "${1:-}" != "--exact-surviving-parent" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-surviving-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
CHILD=pr333-a7-child

echo "PARENT_PIN"
/usr/local/bin/boxweave build-info || true
sha256sum /usr/local/bin/boxweave || true
echo "PARENT_APPARMOR_KERNEL"
cat /sys/module/apparmor/parameters/enabled 2>/dev/null || true
echo "PARENT_SELF_LABEL"
cat /proc/1/attr/current 2>/dev/null || cat /proc/self/attr/current 2>/dev/null || true
echo "PARENT_INCUS"
incus version || true
echo "PARENT_CHILD_LIST"
incus list --all-projects --format csv -c ns46t "$CHILD" || true
echo "PARENT_CHILD_CONFIG"
incus config show "$CHILD" --expanded || true
echo "PARENT_CHILD_SHOW"
incus info "$CHILD" || true
echo "PARENT_PROJECT"
incus project show user-1001 || true

echo "CHILD_SELF"
incus exec "$CHILD" -- cat /proc/1/attr/current || true
echo "CHILD_APPARMOR_KERNEL"
incus exec "$CHILD" -- cat /sys/module/apparmor/parameters/enabled || true
echo "CHILD_INCUS_ENV"
incus exec "$CHILD" -- systemctl show incus.service -p Environment -p ActiveState -p SubState -p FragmentPath || true
echo "CHILD_INCUS_VERSION"
incus exec "$CHILD" -- incus version || true
echo "CHILD_NETWORK"
incus exec "$CHILD" -- incus network list || true
echo "CHILD_STORAGE"
incus exec "$CHILD" -- incus storage list || true
echo "CHILD_ADDR"
incus exec "$CHILD" -- ip -br addr || true
echo "CHILD_DNSMASQ_AA"
incus exec "$CHILD" -- sh -c 'ls -l /etc/apparmor.d/usr.sbin.dnsmasq /usr/sbin/dnsmasq 2>/dev/null; aa-status 2>/dev/null | head -n 40' || true
echo "CHILD_JOURNAL_DNSMASQ"
incus exec "$CHILD" -- sh -c 'journalctl -b -1 --no-pager 2>/dev/null | grep -E "dnsmasq|apparmor_parser|incusbr0|policy admin|Access denied" | tail -n 80' || true
echo "CHILD_JOURNAL_CURRENT"
incus exec "$CHILD" -- sh -c 'journalctl -b 0 --no-pager 2>/dev/null | grep -E "dnsmasq|apparmor_parser|incusbr0|policy admin|Access denied" | tail -n 80' || true
echo "CHILD_INCUSD_LOG"
incus exec "$CHILD" -- sh -c 'tail -n 40 /var/log/incus/incusd.log 2>/dev/null' || true
echo "CHILD_PROFILE_DROPIN"
incus exec "$CHILD" -- sh -c 'ls -l /etc/systemd/system/incus.service.d 2>/dev/null; cat /etc/systemd/system/incus.service.d/* 2>/dev/null' || true
echo "PR333_A7_RECURSION_INSPECT=DONE"
