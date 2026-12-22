#!/bin/sh
# Disposable nested host preparation for PR #333 installed LAN acceptance.
# Runs only as guest root inside an owned, empty, nesting-capable Box.
# Does not install BoxWeave, change outer-host firewall defaults, or assign
# interface groups. Incus must be absent before this script starts.
set -eu

if [ "${1:-}" != "--exact-nesting-host" ]; then
  echo "usage: $0 --exact-nesting-host" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /var/lib/incus
test ! -e /var/lib/boxweave
test ! -e /usr/local/bin/boxweave
. /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 24.04
test "$(ps -p 1 -o comm=)" = systemd

export DEBIAN_FRONTEND=noninteractive
umask 022

apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update -qq
apt-get install -y --no-install-recommends \
  ca-certificates curl gpg git openssl iproute2 python3 nftables conntrack \
  dnsmasq-base zstd build-essential >/dev/null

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
incus version
test -S /var/lib/incus/unix.socket
test -z "$(incus list --all-projects --format csv -c n)"
incus admin init --auto --storage-backend=dir
test -S /var/lib/incus/unix.socket.user

test ! -e /var/lib/boxweave
getent passwd boxweave >/dev/null && {
  echo "boxweave account already exists" >&2
  exit 1
}
mkdir -m 0755 /var/lib/boxweave
mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade
useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave
chmod 0700 /var/lib/boxweave/home
uid="$(id -u boxweave)"
project="user-$uid"
runuser -u boxweave -- incus project list >/dev/null
incus project show "$project" >/dev/null
test "$(incus project get "$project" restricted)" = true
bridge="incusbr-$uid"
incus network show "$bridge" >/dev/null

echo "PR333_NESTED_HOST_SETUP=PASS project=$project bridge=$bridge incus=$(incus version | awk '/Server version/{print $3}')"
ip -br addr
ip route
ip -6 route
nft list tables || true
sysctl net.ipv4.ip_forward net.ipv6.conf.all.forwarding || true
cat /proc/sys/net/bridge/bridge-nf-call-iptables 2>/dev/null || true
cat /proc/sys/net/bridge/bridge-nf-call-ip6tables 2>/dev/null || true
