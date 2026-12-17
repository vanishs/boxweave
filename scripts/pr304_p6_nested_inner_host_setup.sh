#!/usr/bin/env bash
# P6.1: prepare nesting-host OS for an independent Incus (≥7.5 Zabbly).
# Runs as root inside the nesting host Box only. Purges any Ubuntu Incus
# residue from an earlier probe, then installs via nested_lab_prepare.
# Usage: pr304_p6_nested_inner_host_setup.sh --exact-nesting-host
set -euo pipefail
[[ ${1:-} == --exact-nesting-host && $# == 1 ]]
[[ $(id -u) == 0 ]]
. /etc/os-release
[[ $ID == ubuntu && $VERSION_CODENAME == noble ]]

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_nested_lab_prepare.sh"

# Remove Ubuntu-packaged Incus leftovers so nested_lab_prepare preconditions hold.
if dpkg -l 'incus*' 2>/dev/null | grep -q '^ii'; then
  export DEBIAN_FRONTEND=noninteractive
  systemctl stop incus.service incus-user.service 2>/dev/null || true
  apt-get purge -y 'incus*' 'incus-client*' 'incus-agent*' 'incus-base*' 2>/dev/null || true
  apt-get autoremove -y -qq || true
fi
rm -rf /var/lib/incus /var/log/incus
rm -f /etc/apt/sources.list.d/zabbly-incus-stable.sources /etc/apt/keyrings/zabbly.asc
hash -r || true
! command -v incus >/dev/null
[[ ! -e /var/lib/incus ]]

bash "$SCRIPT_DIR/pr304_nested_lab_prepare.sh" --fresh-disposable-nested-lab
incus version
systemctl is-active --quiet incus.service
echo P6_1_INNER_ZABBLY_INCUS_PASS
