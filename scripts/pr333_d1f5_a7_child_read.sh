#!/bin/sh
# Read-only A7 child labels, inner Incus config and policy-load failure.
# Uses the parent's restricted project. Does not reboot, retry init, or change AppArmor.
set -eu

if [ "${1:-}" != "--exact-surviving-parent" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-surviving-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
PROJECT=user-1001
CHILD=pr333-a7-child

echo "PARENT_PID1_LABEL"
cat /proc/1/attr/current
echo "PARENT_INCUS_ENV"
systemctl show incus.service -p Environment -p ActiveState -p SubState || true
echo "CHILD_PID1"
incus --project "$PROJECT" exec "$CHILD" -- cat /proc/1/attr/current
echo "CHILD_SELF_LABEL"
incus --project "$PROJECT" exec "$CHILD" -- cat /proc/self/attr/current
echo "CHILD_KERNEL_AA"
incus --project "$PROJECT" exec "$CHILD" -- cat /sys/module/apparmor/parameters/enabled
echo "CHILD_NS"
incus --project "$PROJECT" exec "$CHILD" -- sh -c 'cat /proc/self/attr/apparmor/current 2>/dev/null; cat /sys/kernel/security/apparmor/features/namespaces/stacked 2>/dev/null; cat /proc/self/uid_map; cat /proc/self/gid_map'
echo "CHILD_INCUS_SERVICE"
incus --project "$PROJECT" exec "$CHILD" -- systemctl show incus.service -p Environment -p ActiveState -p SubState -p FragmentPath -p DropInPaths
echo "CHILD_INCUS_PROC_ENV"
incus --project "$PROJECT" exec "$CHILD" -- sh -c 'pid=$(systemctl show -p MainPID --value incus.service); echo MAINPID=$pid; tr "\0" "\n" < /proc/$pid/environ 2>/dev/null | grep INCUS_SECURITY || true'
echo "CHILD_DROPIN"
incus --project "$PROJECT" exec "$CHILD" -- sh -c 'ls -la /etc/systemd/system/incus.service.d 2>/dev/null || echo NO_DROPIN; cat /etc/systemd/system/incus.service.d/* 2>/dev/null || true'
echo "CHILD_INCUS_VERSION"
incus --project "$PROJECT" exec "$CHILD" -- incus version || true
echo "CHILD_NETWORK"
incus --project "$PROJECT" exec "$CHILD" -- incus network list || true
echo "CHILD_STORAGE"
incus --project "$PROJECT" exec "$CHILD" -- incus storage list || true
echo "CHILD_ADDR"
incus --project "$PROJECT" exec "$CHILD" -- ip -br addr
echo "CHILD_DNSMASQ"
incus --project "$PROJECT" exec "$CHILD" -- sh -c 'ls -l /usr/sbin/dnsmasq /etc/apparmor.d/usr.sbin.dnsmasq 2>/dev/null; aa-status 2>/dev/null | head -n 50'
echo "CHILD_JOURNAL_CURRENT"
incus --project "$PROJECT" exec "$CHILD" -- sh -c 'journalctl -b 0 --no-pager | grep -E "dnsmasq|apparmor_parser|incusbr|policy|Access denied|Failed to load" | tail -n 100' || true
echo "CHILD_JOURNAL_PREV"
incus --project "$PROJECT" exec "$CHILD" -- sh -c 'journalctl -b -1 --no-pager 2>/dev/null | grep -E "dnsmasq|apparmor_parser|incusbr|policy|Access denied|Failed to load" | tail -n 100' || true
echo "CHILD_INCUSD_LOG"
incus --project "$PROJECT" exec "$CHILD" -- sh -c 'tail -n 60 /var/log/incus/incusd.log 2>/dev/null || true'
echo "PR333_A7_CHILD_READ=DONE"
