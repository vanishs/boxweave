#!/usr/bin/env bash
# Inspect L2 LAN nft / groups after a failed cold boot (run on L1).
set -euo pipefail
[[ ${1:-} == --exact-l1-host ]]
[[ $# -eq 1 || $# -eq 2 ]]
NAME=${2:-pr304-p62-host}
[[ $(id -u) == 0 ]]
PROJECT="user-$(id -u boxweave)"
incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
DROP=/etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf
if [[ -f $DROP ]]; then
  mv -f "$DROP" /root/50-boxweave-scoped-guard.conf.p62park
fi
systemctl daemon-reload
systemctl start --job-mode=ignore-dependencies incus.service || true
sleep 2
echo ===NFT_TABLES===
nft list tables || true
echo ===BW_LAN===
nft list table inet bw_lan_06fe7546881abc2d 2>&1 | head -60 || true
echo ===GROUPS===
ip -j -d link show | python3 -c "import json,sys; links=json.load(sys.stdin);\n
[print(x.get(\"ifname\"), x.get(\"group\"), x.get(\"address\"), x.get(\"ifindex\")) for x in links if x.get(\"ifname\") in (\"eth0\",\"incusbr-1001\") or str(x.get(\"ifname\",\"\")).startswith(\"incusbr\")]"
echo ===POLICY===
python3 -c "import json; p=json.load(open(\"/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json\")); print(\"table\",p[\"table\"]); print(\"fence\",p[\"fence_sha256\"]); print(\"guard\",p[\"guard_sha256\"]); print(\"uplinks\",p[\"uplinks\"])"
echo ===DELETE_AND_BOOT===
nft delete table inet bw_lan_06fe7546881abc2d 2>/dev/null || true
# Re-apply groups matching sealed policy if possible.
python3 - <<PY
import json, subprocess
p=json.load(open("/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"))
bridge=p["bridge"]
subprocess.check_call(["ip","link","set","dev",bridge,"group","31415"])
subprocess.check_call(["ip","link","set","dev","eth0","group","31416"])
print("groups reapplied", bridge, flush=True)
PY
/usr/local/bin/boxweave native-scoped-guard-boot
echo guard_rc=$?
test -f /root/50-boxweave-scoped-guard.conf.p62park && mv -f /root/50-boxweave-scoped-guard.conf.p62park "$DROP"
systemctl daemon-reload
systemctl start boxweave.service || true
systemctl is-active --quiet boxweave-scoped-guard.service || systemctl start boxweave-scoped-guard.service
systemctl is-active --quiet incus.service
systemctl is-active --quiet boxweave.service
echo P6_2_L2_NFT_CLEAR_BOOT_PASS
'
