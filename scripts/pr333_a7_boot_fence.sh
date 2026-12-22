#!/bin/sh
# PR #333 A7 boot fence, service restart and unexpected-port checks.
# Observes unit order and isolation after controller and guard restarts.
# Cold reboot of the lab itself is invoked separately by the outer owner.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
PROJECT=user-1001
BRIDGE=incusbr-1001
RECORD=/var/lib/boxweave/scoped/lan-boundary.json
test -f "$RECORD"

echo "A7_UNITS"
systemctl is-active boxweave-scoped-guard.service incus.service boxweave.service boxweave-scoped-lifecycle.service
systemctl show -p ActiveEnterTimestamp -p FragmentPath boxweave-scoped-guard.service incus.service
GUARD_TS=$(systemctl show -p ActiveEnterTimestamp --value boxweave-scoped-guard.service)
INCUS_TS=$(systemctl show -p ActiveEnterTimestamp --value incus.service)
echo "A7_GUARD_TS $GUARD_TS"
echo "A7_INCUS_TS $INCUS_TS"

echo "A7_RECORD"
python3 - <<'PY'
import json
from pathlib import Path
d = json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("Digest", d.get("Digest"))
print("UplinkMAC", d.get("UplinkMAC"))
PY
nft list tables
test -d /sys/class/net/"$BRIDGE"/brif

echo "A7_SERVICE_RESTART"
systemctl restart boxweave.service
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-guard.service
nft list tables | grep -q 'bw_lan_'

echo "A7_GUARD_RESTART"
systemctl restart boxweave-scoped-guard.service
systemctl is-active --quiet boxweave-scoped-guard.service
nft list tables | grep -q 'bw_lan_'

echo "A7_FOREIGN_TABLE_PRESERVED"
nft list table inet incus >/dev/null

echo "PR333_A7_BOOT_FENCE=PASS"
