#!/bin/sh
# Lab-only: install candidate boxweave with BOXWEAVE_PR304_LAN_C2=1 and restart.
# Usage: pr304_ka_c2_controller_enable.sh /path/to/boxweave
set -eu
[ "$#" -eq 1 ] || exit 2
BIN=$(realpath "$1")
[ -x "$BIN" ]
[ "$(id -u)" -eq 0 ]
systemctl is-active --quiet boxweave.service
SHA=$(sha256sum "$BIN" | awk '{print $1}')
install -o root -g root -m 0755 "$BIN" /usr/local/bin/boxweave.new
mv -f /usr/local/bin/boxweave.new /usr/local/bin/boxweave
mkdir -p /etc/systemd/system/boxweave.service.d
cat >/etc/systemd/system/boxweave.service.d/pr304-ka-c2.conf <<CONF
[Service]
Environment=BOXWEAVE_PR304_LAN_C2=1
CONF
systemctl daemon-reload
systemctl restart boxweave.service
systemctl is-active --quiet boxweave.service
# Drop C2 sealed inventory so first Ready reseals under current topology.
rm -f /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/ka-c2-sealed-inventory-v1.json
echo "KA_C2_CONTROLLER_ENABLE_PASS sha=$SHA"
