#!/bin/sh
# Apply INCUS_SECURITY_APPARMOR=false only to this child's own incus.service.
# Verifies ancestor/child enforce labels remain. Does not change host or ancestor confinement.
set -eu

if [ "${1:-}" != "--exact-inner-daemon-only" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-inner-daemon-only" >&2
  exit 2
fi

test "$(id -u)" = 0
echo "CHILD_PID1_BEFORE"
LABEL_BEFORE=$(cat /proc/1/attr/current)
printf '%s\n' "$LABEL_BEFORE"
case "$LABEL_BEFORE" in
  *"(enforce)"*) ;;
  *)
    echo "refusing: child PID1 is not enforce" >&2
    exit 1
    ;;
esac

install -d -m 0755 /etc/systemd/system/incus.service.d
cat > /etc/systemd/system/incus.service.d/pr333-inner-daemon-apparmor.conf <<'EOF'
[Service]
Environment=INCUS_SECURITY_APPARMOR=false
EOF
systemctl daemon-reload
systemctl restart incus.service
sleep 2
echo "INNER_INCUS_ENV_AFTER"
systemctl show incus.service -p Environment -p ActiveState -p SubState
PID=$(systemctl show -p MainPID --value incus.service)
echo "INNER_INCUSD_PROC_ENV"
tr '\0' '\n' < "/proc/$PID/environ" | grep INCUS_SECURITY || true
echo "CHILD_PID1_AFTER_FLAG"
LABEL_AFTER=$(cat /proc/1/attr/current)
printf '%s\n' "$LABEL_AFTER"
test "$LABEL_AFTER" = "$LABEL_BEFORE"

set +e
incus admin init --auto --storage-backend=dir > /tmp/pr333-a7-admin-init-flag.out 2> /tmp/pr333-a7-admin-init-flag.err
INIT_RC=$?
set -e
echo "ADMIN_INIT_FLAG_RC $INIT_RC"
echo "ADMIN_INIT_FLAG_STDOUT"
cat /tmp/pr333-a7-admin-init-flag.out
echo "ADMIN_INIT_FLAG_STDERR"
cat /tmp/pr333-a7-admin-init-flag.err
echo "NETWORK_AFTER_FLAG"
incus network list || true
echo "STORAGE_AFTER_FLAG"
incus storage list || true
echo "JOURNAL_DNSMASQ_FLAG"
journalctl -b 0 --no-pager | grep -E "dnsmasq|apparmor_parser|243|incusbr" | tail -n 40 || true
echo "INCUSD_LOG_FLAG"
tail -n 30 /var/log/incus/incusd.log 2>/dev/null || true
echo "CHILD_PID1_FINAL"
cat /proc/1/attr/current
if [ "$INIT_RC" -eq 0 ] && incus network show incusbr0 >/dev/null 2>&1; then
  echo "PR333_A7_INNER_DAEMON_FLAG=NETWORK_CREATED"
  exit 0
fi
echo "PR333_A7_INNER_DAEMON_FLAG=NETWORK_ABSENT rc=$INIT_RC"
exit 0
