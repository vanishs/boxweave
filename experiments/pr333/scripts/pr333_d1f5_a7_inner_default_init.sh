#!/bin/sh
# Install inner Incus on a fresh enforcing child and attempt default init.
# Does not set INCUS_SECURITY_APPARMOR, change ancestor AppArmor, or retry a prior failure.
set -eu

if [ "${1:-}" != "--exact-fresh-enforcing-child" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-fresh-enforcing-child" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /var/lib/incus
. /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 24.04

echo "CHILD_PID1"
cat /proc/1/attr/current
echo "CHILD_KERNEL_AA"
cat /sys/module/apparmor/parameters/enabled

export DEBIAN_FRONTEND=noninteractive
umask 022
apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update -qq
apt-get install -y --no-install-recommends \
  ca-certificates curl gpg git openssl iproute2 python3 nftables conntrack \
  dnsmasq-base zstd >/dev/null

install -d -m 0755 /etc/apt/keyrings
curl -fsSL --retry 2 --retry-max-time 75 --connect-timeout 15 --max-time 35 \
  https://pkgs.zabbly.com/key.asc -o /tmp/pr333-zabbly.asc
python3 - <<'PY'
import subprocess
text = subprocess.check_output(["gpg", "--show-keys", "--with-colons", "/tmp/pr333-zabbly.asc"], text=True)
want = "4EFC590696CB15B87C73A3AD82CC8797C838DCFD"
for line in text.splitlines():
    fields = line.split(":")
    if fields[0] == "fpr":
        if len(fields) > 9 and fields[9] == want:
            raise SystemExit(0)
        break
raise SystemExit("unexpected Incus signing key")
PY
install -m 0644 /tmp/pr333-zabbly.asc /etc/apt/keyrings/pr333-zabbly.asc
cat > /etc/apt/sources.list.d/pr333-zabbly.sources <<'EOF'
Enabled: yes
Types: deb
URIs: https://pkgs.zabbly.com/incus/stable
Suites: noble
Components: main
Architectures: amd64
Signed-By: /etc/apt/keyrings/pr333-zabbly.asc
EOF
apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update -qq
apt-get install -y --no-install-recommends incus incus-client incus-base >/dev/null
systemctl start incus.service
echo "INNER_INCUS_ENV_BEFORE"
systemctl show incus.service -p Environment -p ActiveState -p SubState
incus version
test -S /var/lib/incus/unix.socket

set +e
incus admin init --auto --storage-backend=dir > /tmp/pr333-a7-admin-init.out 2> /tmp/pr333-a7-admin-init.err
INIT_RC=$?
set -e
echo "ADMIN_INIT_RC $INIT_RC"
echo "ADMIN_INIT_STDOUT"
cat /tmp/pr333-a7-admin-init.out
echo "ADMIN_INIT_STDERR"
cat /tmp/pr333-a7-admin-init.err
echo "NETWORK_AFTER_DEFAULT"
incus network list || true
echo "STORAGE_AFTER_DEFAULT"
incus storage list || true
echo "JOURNAL_DNSMASQ"
journalctl -b 0 --no-pager | grep -E "dnsmasq|apparmor_parser|243|incusbr" | tail -n 60 || true
echo "INCUSD_LOG"
tail -n 40 /var/log/incus/incusd.log 2>/dev/null || true
echo "CHILD_PID1_AFTER"
cat /proc/1/attr/current
if [ "$INIT_RC" -eq 0 ] && incus network show incusbr0 >/dev/null 2>&1; then
  echo "PR333_A7_DEFAULT_INIT=PASS"
  exit 0
fi
echo "PR333_A7_DEFAULT_INIT=FAIL rc=$INIT_RC"
exit 0
