#!/usr/bin/env bash
# P7.3: recovery/retirement — PartialObserved unit, reverse retire,
# duplicate refuse, migrate-interrupt refuse, clean forward + P3 spot.
# Usage: pr304_p7_recovery_retire.sh --exact-product-lab <install.test>
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 2 ]]
[[ $(id -u) == 0 ]]
TESTBIN=$(realpath "$2")
[[ -x $TESTBIN ]]
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
BRIDGE="incusbr-$(id -u boxweave)"
UPLINK=eth0
JOURNAL_DIR=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
POLICY=$JOURNAL_DIR/installed-policy-v1.json
PRE=${BOXWEAVE_PR304_P42_PRE:-/root/pr304-p4/p42-pre-upgrade.json}
# Distinct original for clean forward after reverse (prior journals retained).
FORWARD_ORIGINAL=${BOXWEAVE_PR304_LAN_ORIGINAL:-b0c1d2e3f405968172a3b4c5d6e7f809}

[[ -e $POLICY ]]
[[ -f $PRE ]]

stop_all() {
	incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
		[[ -n $name ]] || continue
		incus stop "$name" --project "$PROJECT" --force || true
	done
}

start_all() {
	incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
		[[ -n $name ]] || continue
		incus start "$name" --project "$PROJECT" || true
	done
	for _ in $(seq 1 90); do
		pending=$(incus list --project "$PROJECT" --format csv -c n,s | awk -F, '$2!="RUNNING"{print}' || true)
		[[ -z $pending ]] && break
		sleep 2
	done
}

snapshot_unrelated_tables() {
	nft -j list tables | python3 -c '
import json,sys
root=json.load(sys.stdin)
names=[]
for entry in root.get("nftables",[]):
  if "table" in entry:
    t=entry["table"]
    name=t.get("name","")
    if name.startswith("bw_lan_"):
      continue
    names.append("%s/%s" % (t.get("family"), name))
print("\n".join(sorted(names)))
'
}

# --- P7.3 unit: partial migrate observation + exact policy remove ---
"$TESTBIN" -test.run '^TestPR304P41PartialMigrationObservation$|^TestPR304P41PolicyRemoveRequiresExactPreimage$' -test.v -test.count=1
echo P7_3_PARTIAL_RETIRE_UNIT_PASS

BEFORE_UNRELATED=$(snapshot_unrelated_tables)
echo "P7_3_UNRELATED_BEFORE_COUNT=$(echo "$BEFORE_UNRELATED" | grep -c . || true)"

# --- Live reverse retirement ---
stop_all
bash "$SCRIPT_DIR/pr304_p4_lan_reverse.sh" --exact-product-lab "$TESTBIN"
[[ ! -e $POLICY ]]
# Guard table must be absent after exact retirement.
python3 - <<PY
import json,subprocess,sys
raw=subprocess.check_output(["nft","-j","list","tables"], text=True)
root=json.loads(raw)
for entry in root.get("nftables",[]):
  t=entry.get("table")
  if not t: continue
  name=t.get("name","")
  if name.startswith("bw_lan_"):
    print("unexpected LAN table after reverse:", name, file=sys.stderr)
    sys.exit(1)
print("P7_3_RETIRE_TABLE_ABSENT")
PY
echo P7_3_REVERSE_RETIRE_PASS

# --- Duplicate reverse refuse (policy already retired) ---
set +e
bash "$SCRIPT_DIR/pr304_p4_lan_reverse.sh" --exact-product-lab "$TESTBIN"
dup_rc=$?
set -e
[[ $dup_rc -ne 0 ]]
echo P7_3_DUPLICATE_REVERSE_REFUSE_PASS

# --- Migrate interrupt: orphan bw_lan table without installed policy ---
ORPHAN=bw_lan_deadbeefcafef00d
nft add table inet "$ORPHAN"
# Groups may still carry exclusive markers from reverse; reset for forward
# preflight, then let migrate script re-apply reviewed markers — but orphan
# must refuse before apply.
ip link set dev "$BRIDGE" group default
ip link set dev "$UPLINK" group default
set +e
bash "$SCRIPT_DIR/pr304_p4_lan_migrate.sh" --exact-product-lab "$TESTBIN"
orphan_rc=$?
set -e
[[ $orphan_rc -ne 0 ]]
[[ ! -e $POLICY ]]
nft delete table inet "$ORPHAN"
echo P7_3_MIGRATE_INTERRUPT_REFUSE_PASS

# --- Clean forward after retirement ---
ip link set dev "$BRIDGE" group default
ip link set dev "$UPLINK" group default
export BOXWEAVE_PR304_LAN_ORIGINAL="$FORWARD_ORIGINAL"
bash "$SCRIPT_DIR/pr304_p4_lan_migrate.sh" --exact-product-lab "$TESTBIN"
[[ -e $POLICY ]]
python3 - <<PY
import json
p=json.load(open("$POLICY"))
assert p.get("identity")=="topology-lan-v1", p
assert p.get("project")=="$PROJECT" and p.get("bridge")=="$BRIDGE", p
print("P7_3_FORWARD_POLICY="+p.get("table",""))
PY
echo P7_3_CLEAN_FORWARD_PASS

start_all
# Re-run affected P3/P4 topology LAN allow spot-check on retained inventory.
python3 "$SCRIPT_DIR/pr304_p4_post_migrate_packets.py" "$PRE"
echo P7_3_P3_SPOT_AFTER_RECOVERY_PASS

AFTER_UNRELATED=$(snapshot_unrelated_tables)
if [[ "$BEFORE_UNRELATED" != "$AFTER_UNRELATED" ]]; then
	echo "unrelated nft tables drifted after recovery/retire" >&2
	before_file=$(mktemp)
	after_file=$(mktemp)
	printf '%s\n' "$BEFORE_UNRELATED" >"$before_file"
	printf '%s\n' "$AFTER_UNRELATED" >"$after_file"
	diff -u "$before_file" "$after_file" >&2 || true
	rm -f "$before_file" "$after_file"
	exit 1
fi
echo P7_3_UNRELATED_NFT_PRESERVED_PASS

echo P7_3_RECOVERY_RETIRE_PASS
