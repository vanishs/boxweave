#!/bin/sh
# PR #333 A7 nested cold-boot fence observation after services settle.
# Waits for guard, Incus, controller and lifecycle units, then records
# boot activation order and autostart. Does not restart services.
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

echo "A7P_BUILD"
/usr/local/bin/boxweave build-info
echo "A7P_UPTIME"
cat /proc/uptime

i=0
while [ "$i" -lt 90 ]; do
  if systemctl is-active --quiet boxweave-scoped-guard.service \
    && systemctl is-active --quiet incus.service \
    && systemctl is-active --quiet boxweave.service \
    && systemctl is-active --quiet boxweave-scoped-lifecycle.service \
    && test -d /sys/class/net/"$BRIDGE"; then
    break
  fi
  i=$((i + 1))
  sleep 1
done

echo "A7P_UNITS"
systemctl is-active boxweave-scoped-guard.service incus.service boxweave.service boxweave-scoped-lifecycle.service
systemctl is-active --quiet boxweave-scoped-guard.service
systemctl is-active --quiet incus.service
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-lifecycle.service
test -d /sys/class/net/"$BRIDGE"

GUARD_TS=$(systemctl show -p ActiveEnterTimestamp --value boxweave-scoped-guard.service)
INCUS_TS=$(systemctl show -p ActiveEnterTimestamp --value incus.service)
echo "A7_GUARD_TS $GUARD_TS"
echo "A7_INCUS_TS $INCUS_TS"
python3 - "$GUARD_TS" "$INCUS_TS" <<'PY'
import sys
from datetime import datetime
fmt = "%a %Y-%m-%d %H:%M:%S %Z"
if not sys.argv[1] or not sys.argv[2]:
    raise SystemExit("missing unit activation timestamp")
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
import time
project="user-1001"
deadline=time.time()+90
while True:
    raw=subprocess.check_output(["incus","list","--project",project,"--format","csv","-c","n,s,config:boot.autostart"], text=True)
    bad=[]
    for line in raw.splitlines():
        name, state, autostart = (line.split(",")+["","",""])[:3]
        if autostart.lower()=="true" and state.upper()!="RUNNING":
            bad.append(line)
    if not bad:
        print(raw, end="")
        print("A7P_AUTOSTART=PASS")
        break
    if time.time()>=deadline:
        print(raw, end="")
        raise SystemExit("autostart Boxes not Running: " + "; ".join(bad))
    time.sleep(2)
PY
echo "PR333_A7_POSTBOOT=PASS"
