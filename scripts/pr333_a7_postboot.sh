#!/bin/sh
# PR #333 A7 nested cold-boot fence observation.
# Records unit order and autostart after the outer owner restarts this lab.
# Does not restart services, so timestamps remain the boot activation times.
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
test -d /sys/class/net/"$BRIDGE"

echo "A7P_BUILD"
/usr/local/bin/boxweave build-info
echo "A7P_UPTIME"
cat /proc/uptime
echo "A7P_UNITS"
systemctl is-active boxweave-scoped-guard.service incus.service boxweave.service boxweave-scoped-lifecycle.service
GUARD_TS=$(systemctl show -p ActiveEnterTimestamp --value boxweave-scoped-guard.service)
INCUS_TS=$(systemctl show -p ActiveEnterTimestamp --value incus.service)
echo "A7_GUARD_TS $GUARD_TS"
echo "A7_INCUS_TS $INCUS_TS"
python3 - "$GUARD_TS" "$INCUS_TS" <<'PY'
import sys
from datetime import datetime
fmt = "%a %Y-%m-%d %H:%M:%S %Z"
guard = datetime.strptime(sys.argv[1], fmt)
incus = datetime.strptime(sys.argv[2], fmt)
if not guard <= incus:
    raise SystemExit(f"guard started after Incus: {sys.argv[1]} > {sys.argv[2]}")
print("A7P_FENCE_BEFORE_INCUS=PASS")
PY
python3 - <<'PY'
import json
from pathlib import Path
d=json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("Digest", d.get("Digest"))
PY
nft list tables
nft list tables | grep -q 'bw_lan_'
echo "A7P_AUTOSTART"
incus list --project "$PROJECT" --format csv -c n,s,config:boot.autostart
python3 - <<'PY'
import subprocess
project="user-1001"
raw=subprocess.check_output(["incus","list","--project",project,"--format","csv","-c","n,s,config:boot.autostart"], text=True)
print(raw, end="")
bad=[]
for line in raw.splitlines():
    name, state, autostart = (line.split(",")+["","",""])[:3]
    if autostart.lower()=="true" and state.upper()!="RUNNING":
        bad.append(line)
if bad:
    raise SystemExit("autostart Boxes not Running: " + "; ".join(bad))
print("A7P_AUTOSTART=PASS")
PY
echo "PR333_A7_POSTBOOT=PASS"
