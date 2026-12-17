#!/bin/sh
# Lab-only: install candidate boxweave with BOXWEAVE_PR304_LAN_C2=1 on
# both boxweave.service and boxweave-scoped-lifecycle.service, restart both.
# Usage: pr304_ka_c2_controller_enable_v2.sh /path/to/boxweave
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
mkdir -p /etc/systemd/system/boxweave-scoped-lifecycle.service.d
cat >/etc/systemd/system/boxweave-scoped-lifecycle.service.d/pr304-ka-c2.conf <<CONF
[Service]
Environment=BOXWEAVE_PR304_LAN_C2=1
CONF
systemctl daemon-reload
systemctl restart boxweave-scoped-lifecycle.service
systemctl restart boxweave.service
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-lifecycle.service
# Drop C2 sealed inventory so first Ready reseals under current topology.
rm -f /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/ka-c2-sealed-inventory-v1.json
# Prove both processes see C2.
# Patterns must match argv after the binary path (serve … / native-scoped-lifecycle-serve).
for pat in '/usr/local/bin/boxweave serve' '/usr/local/bin/boxweave native-scoped-lifecycle-serve'; do
  pid=$(pgrep -f "$pat" | head -1)
  [ -n "$pid" ]
  tr '\0' '\n' </proc/$pid/environ | grep -q '^BOXWEAVE_PR304_LAN_C2=1$'
done
echo "KA_C2_CONTROLLER_ENABLE_PASS sha=$SHA lifecycle=restarted"
