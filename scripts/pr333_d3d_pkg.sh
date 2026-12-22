#!/bin/sh
# Disposable package preparation for PR #333 HEAD d3d969da nested labs.
# Does not install Incus, BoxWeave, or change firewall defaults.
set -eu

if [ "${1:-}" != "--exact-clean-lab" ]; then
  echo "usage: $0 --exact-clean-lab" >&2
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
  dnsmasq-base zstd build-essential tcpdump >/dev/null
echo "PR333_D3D_PKG=PASS"
