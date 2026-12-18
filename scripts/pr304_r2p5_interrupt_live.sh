#!/usr/bin/env bash
# R2-P5 live interrupt/boot/tamper on an activated topology-lan-v1 product lab.
# Does not require install.test unit fixtures; exercises service restart,
# corrupt-policy refuse, and missing-table boot restore.
# Usage: pr304_r2p5_interrupt_live.sh --exact-product-lab
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 1 ]]
[[ $(id -u) == 0 ]]

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
POLICY=$JOURNAL/installed-policy-v1.json
FENCE=$JOURNAL/installed-fence-plan-v1.json
GUARD=$JOURNAL/installed-guard-plan-v1.json
WORK=$JOURNAL/installed-workload-v1.json
INV=$JOURNAL/installed-inventory-v1.json
for f in "$POLICY" "$FENCE" "$GUARD"; do
  [[ -f $f ]]
done
systemctl is-active --quiet boxweave.service
IDENTITY=$(python3 -c "import json; print(json.load(open('$POLICY'))['identity'])")
[[ $IDENTITY == topology-lan-v1 ]]
TABLE=$(python3 -c "import json; print(json.load(open('$POLICY'))['table'])")
nft list table inet "$TABLE" >/dev/null
echo "R2P5_LIVE_PREFLIGHT table=$TABLE identity=$IDENTITY"

if [[ -f $WORK && -f $INV ]]; then
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$WORK" "$INV")
elif [[ -f $WORK ]]; then
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$WORK")
elif [[ -f $INV ]]; then
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$INV")
else
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD")
fi

systemctl start incus.socket --job-mode=ignore-dependencies || true
systemctl start incus.service --job-mode=ignore-dependencies || systemctl start incus.service
systemctl restart boxweave.service
systemctl restart boxweave-scoped-lifecycle.service
systemctl restart boxweave-scoped-guard.service --job-mode=ignore-dependencies || \
  systemctl restart boxweave-scoped-guard.service
for i in $(seq 1 90); do
  systemctl is-active --quiet boxweave.service &&
    systemctl is-active --quiet boxweave-scoped-guard.service &&
    systemctl is-active --quiet boxweave-scoped-lifecycle.service &&
    systemctl is-active --quiet incus.service &&
    nft list table inet "$TABLE" >/dev/null 2>&1 && break
  sleep 1
done
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-guard.service
systemctl is-active --quiet boxweave-scoped-lifecycle.service
systemctl is-active --quiet incus.service
if [[ -f $WORK && -f $INV ]]; then
  AFTER=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$WORK" "$INV")
elif [[ -f $WORK ]]; then
  AFTER=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$WORK")
elif [[ -f $INV ]]; then
  AFTER=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$INV")
else
  AFTER=$(sha256sum "$POLICY" "$FENCE" "$GUARD")
fi
[[ $BEFORE == "$AFTER" ]]
nft list table inet "$TABLE" >/dev/null
STATUS=$(sudo /usr/local/bin/boxweave native-lan-topology-status)
python3 -c "import json,sys; s=json.loads(sys.argv[1]); assert s.get('ready_ok') is True; assert s.get('ready_identity')=='topology-lan-v1'" "$STATUS"
echo R2P5_LIVE_RESTART_BOOT_PASS

cp -a "$POLICY" "$POLICY.bak.r2p5"
printf '{not-json' >"$POLICY"
chmod 0600 "$POLICY"
nft delete table inet "$TABLE" || true
set +e
systemctl restart boxweave-scoped-guard.service
sleep 2
systemctl restart boxweave-scoped-lifecycle.service
sleep 5
set -e
if nft list table inet "$TABLE" >/dev/null 2>&1; then
  echo "corrupt policy still restored owned LAN table" >&2
  mv -f "$POLICY.bak.r2p5" "$POLICY"
  exit 1
fi
echo R2P5_LIVE_POLICY_TAMPER_REFUSE_PASS
mv -f "$POLICY.bak.r2p5" "$POLICY"
chmod 0600 "$POLICY"
systemctl restart boxweave-scoped-guard.service
systemctl restart boxweave-scoped-lifecycle.service
for i in $(seq 1 90); do
  if nft list table inet "$TABLE" >/dev/null 2>&1; then
    break
  fi
  sleep 1
  if [[ $i == 90 ]]; then
    echo "LAN table not restored after policy repair" >&2
    exit 1
  fi
done
echo R2P5_LIVE_POLICY_REPAIR_RESTORE_PASS

nft delete table inet "$TABLE"
if nft list table inet "$TABLE" >/dev/null 2>&1; then
  echo "table still present after delete" >&2
  exit 1
fi
systemctl restart boxweave-scoped-guard.service
systemctl restart boxweave-scoped-lifecycle.service
for i in $(seq 1 90); do
  if nft list table inet "$TABLE" >/dev/null 2>&1; then
    echo R2P5_LIVE_MISSING_TABLE_BOOT_RESTORE_PASS
    break
  fi
  sleep 1
  if [[ $i == 90 ]]; then
    echo "LAN table not restored after boot" >&2
    exit 1
  fi
done
nft list table inet "$TABLE" >/dev/null
systemctl is-active --quiet boxweave.service
STATUS2=$(sudo /usr/local/bin/boxweave native-lan-topology-status)
python3 -c "import json,sys; s=json.loads(sys.argv[1]); assert s.get('ready_ok') is True; assert s.get('ready_identity')=='topology-lan-v1'" "$STATUS2"
echo "R2P5_LIVE_POST_STATUS=$STATUS2"
echo KA_R2P5_INTERRUPT_LIVE_SCRIPT_PASS
