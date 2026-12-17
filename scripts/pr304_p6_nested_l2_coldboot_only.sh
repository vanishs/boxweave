#!/usr/bin/env bash
# Deliver an updated boxweave into L2 and prove cold boot controller return.
# Usage:
#   pr304_p6_nested_l2_coldboot_only.sh --exact-l1-host \
#     /path/to/boxweave <sha256> [l2-host-name]
set -euo pipefail
[[ ${1:-} == --exact-l1-host ]]
[[ $# -eq 3 || $# -eq 4 ]]
CANDIDATE=$(realpath "$2")
SHA=$3
NAME=${4:-pr304-p62-host}
[[ -f $CANDIDATE && ${#SHA} -eq 64 ]]
[[ $(sha256sum "$CANDIDATE" | awk '{print $1}') == "$SHA" ]]
[[ $(id -u) == 0 ]]
PROJECT="user-$(id -u boxweave)"
incus list "$NAME" --project "$PROJECT" -c n,s >/dev/null

incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
systemctl kill -s SIGKILL boxweave-scoped-guard.service boxweave.service boxweave-scoped-lifecycle.service 2>/dev/null || true
systemctl stop boxweave.service boxweave-scoped-lifecycle.service boxweave-scoped-guard.service 2>/dev/null || true
pkill -9 -x boxweave 2>/dev/null || true
sleep 1
'
incus file push --uid 0 --gid 0 --mode 0755 "$CANDIDATE" \
  "$NAME/usr/local/bin/boxweave.new" --project "$PROJECT"
incus exec "$NAME" --project "$PROJECT" -- \
  bash -lc "mv -f /usr/local/bin/boxweave.new /usr/local/bin/boxweave; test \$(sha256sum /usr/local/bin/boxweave | awk '{print \$1}') = '$SHA'"
echo P6_2_L2_BINARY_DELIVER_PASS

# Ensure Requires drop-in is present for real cold-boot proof.
incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
DROP=/etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf
if [[ ! -f $DROP && -f /root/50-boxweave-scoped-guard.conf.p62park ]]; then
  mv -f /root/50-boxweave-scoped-guard.conf.p62park "$DROP"
fi
test -f "$DROP"
rm -f /etc/systemd/system/incus.service.d/60-p62-boot-recover.conf
systemctl daemon-reload
'

incus stop "$NAME" --project "$PROJECT"
incus start "$NAME" --project "$PROJECT"
for _ in $(seq 1 120); do
  if incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-guard.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet incus.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-lifecycle.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave.service 2>/dev/null; then
    break
  fi
  sleep 2
done
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-guard.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet incus.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-lifecycle.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave.service
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-fence-plan-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-guard-plan-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-workload-v1.json
# LAN table should be restored by lifecycle after the bridge appears.
incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
python3 - <<PY
import json, subprocess
p=json.load(open("/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"))
table=p["table"]
raw=subprocess.check_output(["nft","-j","list","tables"], text=True)
data=json.loads(raw)
names=[e["table"]["name"] for e in data.get("nftables",[]) if "table" in e and e["table"].get("family")=="inet"]
assert table in names, (table, names)
print("P62_LAN_TABLE_LIVE="+table, flush=True)
PY
'
echo P6_2_L2_COLD_BOOT_CONTROLLER_PASS
