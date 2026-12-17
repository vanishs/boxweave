#!/usr/bin/env bash
# PR 304 P1: prepare only a fresh disposable Ubuntu 24.04 nested lab.
# No controller or ACL changes. Do not run on the outer host.
set -euo pipefail
[[ ${1:-} == --fresh-disposable-nested-lab && $# == 1 ]]
[[ $(id -u) == 0 ]]
. /etc/os-release
[[ $ID == ubuntu && $VERSION_CODENAME == noble ]]
! command -v incus >/dev/null
[[ ! -e /var/lib/incus && ! -e /etc/apt/sources.list.d/zabbly-incus-stable.sources && ! -e /etc/apt/keyrings/zabbly.asc ]]
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gpg git
key=$(mktemp)
trap 'rm -f "$key"' EXIT
curl --fail --silent --show-error --location --max-time 60 https://pkgs.zabbly.com/key.asc -o "$key"
fingerprint=$(gpg --batch --show-keys --with-colons "$key" | awk -F: '$1=="fpr" { print $10; exit }')
[[ "$fingerprint" == 4EFC590696CB15B87C73A3AD82CC8797C838DCFD ]]
install -d -m 0755 /etc/apt/keyrings
install -m 0644 "$key" /etc/apt/keyrings/zabbly.asc
cat > /etc/apt/sources.list.d/zabbly-incus-stable.sources <<EOF
Enabled: yes
Types: deb
URIs: https://pkgs.zabbly.com/incus/stable
Suites: noble
Components: main
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/zabbly.asc
EOF
apt-get update
apt-cache policy incus
version=$(apt-cache policy incus | awk '/Candidate:/ {print $2}')
dpkg --compare-versions "${version#*:}" ge 7.5
apt-get install -y "incus=$version"
incus version
incus admin waitready --timeout=60
# API readiness can precede systemd active: ExecStartPost runs its own
# waitready, so is-active may still report "activating" (exit 3).
for _ in $(seq 1 120); do
  if systemctl is-active --quiet incus.service; then
    break
  fi
  sleep 1
done
systemctl is-active --quiet incus.service
systemctl is-active incus.service
incus project list
incus storage list
incus network list
