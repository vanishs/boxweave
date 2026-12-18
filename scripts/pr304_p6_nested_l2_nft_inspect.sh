#!/usr/bin/env bash
# Read-only L2 LAN nft / group / policy inspect (run on L1 against nested L2).
# Never parks Incus drop-ins, never ignore-dependencies starts, never deletes
# nft tables, never rewrites interface groups, never restarts services.
set -euo pipefail
[[ ${1:-} == --exact-l1-host ]]
[[ $# -eq 1 || $# -eq 2 ]]
NAME=${2:-pr304-p62-host}
[[ $(id -u) == 0 ]]
PROJECT="user-$(id -u boxweave)"

# Guest inspect is strictly observational. Any non-zero from the guest still
# surfaces; L1 does not mutate Host or guest configuration to "recover".
incus exec "$NAME" --project "$PROJECT" -- bash -s <<'GUEST'
set -euo pipefail
echo ===NFT_TABLES===
nft list tables || true
echo ===BW_LAN_TABLES===
nft -j list tables 2>/dev/null | python3 -c '
import json, sys
raw = sys.stdin.read()
if not raw.strip():
    raise SystemExit(0)
root = json.loads(raw)
for entry in root.get("nftables", []):
    if not isinstance(entry, dict) or len(entry) != 1:
        continue
    key, val = next(iter(entry.items()))
    if key != "table" or not isinstance(val, dict):
        continue
    name = val.get("name", "")
    if isinstance(name, str) and name.startswith("bw_lan_"):
        print(val.get("family"), name, val.get("handle"))
'
echo ===GROUPS===
ip -j -d link show | python3 -c '
import json, sys
links = json.load(sys.stdin)
want = {"eth0", "incusbr-1001"}
for x in links:
    name = x.get("ifname") or ""
    if name in want or str(name).startswith("incusbr"):
        print(name, x.get("group"), x.get("address"), x.get("ifindex"))
'
POLICY=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
echo ===POLICY===
if [[ -f $POLICY ]]; then
  python3 -c '
import json
p = json.load(open("/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"))
print("table", p.get("table"))
print("fence", p.get("fence_sha256"))
print("guard", p.get("guard_sha256"))
print("uplinks", p.get("uplinks"))
print("inventory_sealed", p.get("inventory_sealed"))
'
else
  echo POLICY_ABSENT
fi
echo ===DROPIN===
DROP=/etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf
if [[ -f $DROP ]]; then
  echo DROPIN_PRESENT path=$DROP
else
  echo DROPIN_ABSENT
fi
# Detect leftover park from historical mutating inspect; never restore here.
if [[ -f /root/50-boxweave-scoped-guard.conf.p62park ]]; then
  echo PARK_LEFTOVER_PRESENT /root/50-boxweave-scoped-guard.conf.p62park
fi
echo ===SERVICES===
for u in boxweave-scoped-guard.service incus.service boxweave.service boxweave-scoped-lifecycle.service; do
  printf "%s " "$u"
  systemctl is-active "$u" 2>/dev/null || echo inactive
done
echo P6_2_L2_NFT_INSPECT_READONLY_PASS
GUEST
