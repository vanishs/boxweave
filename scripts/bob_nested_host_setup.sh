#!/bin/sh
# Prepare an independent Incus host inside an owned, empty, nesting-capable Box.
# Does not install BoxWeave, change outer-host policy, or reuse a populated lab.
set -eu

if [ "${1:-}" != "--exact-nesting-host" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-nesting-host" >&2
  exit 2
fi

refuse() {
  echo "$1" >&2
  exit 1
}

[ "$(id -u)" = 0 ] || refuse "root required"
[ ! -e /var/lib/incus ] || refuse "populated Incus tree"
[ ! -e /var/lib/boxweave ] || refuse "populated BoxWeave tree"
[ ! -e /usr/local/bin/boxweave ] || refuse "installed BoxWeave binary"
[ ! -e /etc/apt/sources.list.d/zabbly-incus-stable.sources ] || refuse "existing Incus apt source"
[ ! -e /etc/apt/keyrings/zabbly.asc ] || refuse "existing Incus signing key"
. /etc/os-release
SUITE=""
case "$ID:$VERSION_ID" in
  ubuntu:24.04) SUITE=noble ;;
  ubuntu:26.04) SUITE=resolute ;;
  debian:12) SUITE=bookworm ;;
  debian:13) SUITE=trixie ;;
  *) refuse "first-wave Ubuntu 24.04/26.04 or Debian 12/13 required" ;;
esac
[ "$(ps -p 1 -o comm=)" = systemd ] || refuse "systemd PID 1 required"

export DEBIAN_FRONTEND=noninteractive
umask 022

apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update -qq
apt-get install -y --no-install-recommends \
  ca-certificates curl gpg git openssl iproute2 python3 nftables conntrack \
  dnsmasq-base zstd build-essential >/dev/null

KEY=$(mktemp)
trap 'rm -f "$KEY"' EXIT
curl -fsSL --retry 2 --retry-max-time 75 --connect-timeout 15 --max-time 35 \
  https://pkgs.zabbly.com/key.asc -o "$KEY"
python3 - "$KEY" <<'PY'
import subprocess, sys
text = subprocess.check_output(["gpg", "--show-keys", "--with-colons", sys.argv[1]], text=True)
want = "4EFC590696CB15B87C73A3AD82CC8797C838DCFD"
for line in text.splitlines():
    fields = line.split(":")
    if fields[0] == "fpr":
        if len(fields) > 9 and fields[9] == want:
            raise SystemExit(0)
        break
raise SystemExit("unexpected Incus signing key")
PY
install -d -m 0755 /etc/apt/keyrings
install -m 0644 "$KEY" /etc/apt/keyrings/zabbly.asc
ARCH=$(dpkg --print-architecture)
cat > /etc/apt/sources.list.d/zabbly-incus-stable.sources <<EOF
Enabled: yes
Types: deb
URIs: https://pkgs.zabbly.com/incus/stable
Suites: $SUITE
Components: main
Architectures: $ARCH
Signed-By: /etc/apt/keyrings/zabbly.asc
EOF
apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update -qq
VERSION=$(apt-cache policy incus | awk '/Candidate:/ {print $2}')
dpkg --compare-versions "${VERSION#*:}" ge 7.5
apt-get install -y --no-install-recommends "incus=$VERSION" incus-client >/dev/null
systemctl start incus.service
incus admin waitready --timeout=60
i=0
while [ "$i" -lt 120 ]; do
  if systemctl is-active --quiet incus.service; then
    break
  fi
  i=$((i + 1))
  sleep 1
done
systemctl is-active --quiet incus.service
test -S /var/lib/incus/unix.socket
test -z "$(incus list --all-projects --format csv -c n)"
# An enforce guest cannot administer a new AppArmor policy namespace.
# Disable Incus AppArmor integration only for this inner daemon. The
# ancestor label must stay enforce; never fall back to unconfined.
AA=$(cat /proc/1/attr/current)
case "$AA" in
  *"(enforce)")
    mkdir -p /etc/systemd/system/incus.service.d
    printf '%s\n' '[Service]' 'Environment=INCUS_SECURITY_APPARMOR=false' \
      > /etc/systemd/system/incus.service.d/90-lab-inherited-enforce.conf
    systemctl daemon-reload
    systemctl restart incus.service
    incus admin waitready --timeout=60
    AFTER=$(cat /proc/1/attr/current)
    [ "$AFTER" = "$AA" ] || refuse "ancestor AppArmor changed"
    ENV=$(systemctl show incus.service -p Environment --value)
    echo "$ENV" | grep -F 'INCUS_SECURITY_APPARMOR=false' >/dev/null
    ;;
esac
incus admin init --auto --storage-backend=dir
test -S /var/lib/incus/unix.socket
incus version
echo "BOB_NESTED_HOST_SETUP=PASS incus=$(incus version | awk '/Server version/{print $3}') arch=$ARCH"
