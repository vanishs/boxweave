#!/usr/bin/env bash
# P7.1/P7.2: interrupted policy path (unit) + live restart/boot + policy tamper refuse.
# Usage: pr304_p7_interrupt_boot.sh --exact-product-lab <install.test>
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 2 ]]
[[ $(id -u) == 0 ]]
TESTBIN=$(realpath "$2")
[[ -x $TESTBIN ]]
systemctl is-active --quiet boxweave.service
POLICY=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
FENCE=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-fence-plan-v1.json
GUARD=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-guard-plan-v1.json
WORK=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-workload-v1.json
INV=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-inventory-v1.json
# Workload/inventory seals are required for InventorySealed activate/migrate;
# older historically unsealed labs may omit them (preflight notes absence).
for f in "$POLICY" "$FENCE" "$GUARD"; do
  [[ -f $f ]]
done
if [[ -f $WORK ]]; then
  echo P7_PREFLIGHT_WORKLOAD_PRESENT
else
  echo P7_PREFLIGHT_WORKLOAD_ABSENT
fi
if [[ -f $INV ]]; then
  echo P7_PREFLIGHT_INVENTORY_SEAL_PRESENT
else
  echo P7_PREFLIGHT_INVENTORY_SEAL_ABSENT
fi
SEALED=$(python3 -c "import json; print(bool(json.load(open('$POLICY')).get('inventory_sealed')))")
echo "P7_PREFLIGHT_INVENTORY_SEALED=$SEALED"
TABLE=$(python3 -c "import json; print(json.load(open('$POLICY'))['table'])")
nft list table inet "$TABLE" >/dev/null
echo "P7_PREFLIGHT_TABLE=$TABLE"

# --- P7.1 unit: fence-first, leave-fence, lost-ACK UNKNOWN, no replay ---
"$TESTBIN" -test.run '^TestPR304P22' -test.v -test.count=1
echo P7_1_FENCE_UNKNOWN_UNIT_PASS

# --- P7.1/P7.2 unit: boot restore / tamper refuse / durable plans ---
"$TESTBIN" -test.run '^TestPR304P23' -test.v -test.count=1
echo P7_2_BOOT_POLICY_UNIT_PASS

# --- P7.2 live: controller + Incus restart; independent boot restore ---
# Prefer sha256sum argv over bash arrays so `sh -n` (quality-gate) accepts this file.
# Prefer sha256sum argv over bash arrays so `sh -n` (quality-gate) accepts this file.
if [[ -f $WORK && -f $INV ]]; then
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$WORK" "$INV")
elif [[ -f $WORK ]]; then
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$WORK")
elif [[ -f $INV ]]; then
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD" "$INV")
else
  BEFORE=$(sha256sum "$POLICY" "$FENCE" "$GUARD")
fi
# Keep Incus up first: older boots still dial Incus when durable plans are absent.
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
echo P7_2_LIVE_RESTART_BOOT_PASS

# --- P7.1 live: corrupt installed-policy so Load fails closed (no silent restore) ---
cp -a "$POLICY" "$POLICY.bak.p7"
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
  mv -f "$POLICY.bak.p7" "$POLICY"
  exit 1
fi
echo P7_1_POLICY_TAMPER_REFUSE_PASS
mv -f "$POLICY.bak.p7" "$POLICY"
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
echo P7_1_POLICY_REPAIR_RESTORE_PASS

# --- P7.2 live: missing guard table then boot restore ---
nft delete table inet "$TABLE"
if nft list table inet "$TABLE" >/dev/null 2>&1; then
  echo "table still present after delete" >&2
  exit 1
fi
systemctl restart boxweave-scoped-guard.service
systemctl restart boxweave-scoped-lifecycle.service
for i in $(seq 1 90); do
  if nft list table inet "$TABLE" >/dev/null 2>&1; then
    echo P7_2_MISSING_TABLE_BOOT_RESTORE_PASS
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
echo P7_INTERRUPT_BOOT_PASS
