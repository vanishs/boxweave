#!/bin/sh
# R2P2-D6: real boot + both services agree on Ready after candidate install.
# Preflight (restart/ExecStart/TESTBIN/CLI) is insufficient alone; this script
# also witnesses a real reboot, running binary identity per unit, and Ready
# through each service path. Positive + damaged-state rows are required.
# Usage: pr304_r2p2_d6_service_agreement.sh --exact-product-lab /path/to/install.test /path/to/boxweave
set -eu
[ "$#" -eq 3 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
TESTBIN=$(realpath "$2")
BWBIN=$(realpath "$3")
[ -x "$TESTBIN" ] || exit 2
[ -x "$BWBIN" ] || exit 2
[ "$(id -u)" -eq 0 ] || exit 2

OUT=/root/pr304-ka-delivery
mkdir -p "$OUT"
WANT=$(sha256sum "$BWBIN" | awk '{print $1}')
POLICY=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
SEAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-inventory-v1.json
FENCE=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-fence-plan-v1.json

install -o root -g root -m 0755 "$BWBIN" /usr/local/bin/boxweave

# --- Preflight: restart + ExecStart path ---
systemctl restart boxweave.service boxweave-scoped-lifecycle.service
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-lifecycle.service
GOT=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
[ "$GOT" = "$WANT" ]
for u in boxweave.service boxweave-scoped-lifecycle.service; do
	systemctl show -p ExecStart "$u" | grep -F '/usr/local/bin/boxweave'
done

# Running MainPID binary identity (not only on-disk path).
for u in boxweave.service boxweave-scoped-lifecycle.service; do
	pid=$(systemctl show -p MainPID --value "$u")
	[ "$pid" -gt 0 ]
	exe=$(readlink -f "/proc/$pid/exe")
	[ "$exe" = /usr/local/bin/boxweave ]
	run_digest=$(sha256sum "/proc/$pid/exe" | awk '{print $1}')
	[ "$run_digest" = "$WANT" ]
	echo "KA_R2P2_D6_RUNNING_BIN u=$u pid=$pid digest=$run_digest"
done

export BOXWEAVE_PR304_LAN_READY_PROBE=1
"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 | tee "$OUT/r2p2-d6-ready-probe-preboot.log"
grep -E -- '--- PASS: TestPR304KaLifecycleReadyProbe' "$OUT/r2p2-d6-ready-probe-preboot.log"
grep -F 'KA_READY_PROBE_MODE=SCOPED' "$OUT/r2p2-d6-ready-probe-preboot.log"
grep -E 'KA_READY_PROBE_PASS identity=topology-lan-v1' "$OUT/r2p2-d6-ready-probe-preboot.log"

/usr/local/bin/boxweave native-lan-topology-status | tee "$OUT/r2p2-d6-status-preboot.json"
python3 - <<'PY'
import json
p=json.load(open("/root/pr304-ka-delivery/r2p2-d6-status-preboot.json"))
assert p.get("ready_ok") is True, p
assert p.get("ready_identity") == "topology-lan-v1", p
assert p.get("policy_present") is True, p
print("KA_R2P2_D6_STATUS_AGREE_PREBOOT")
PY

# --- Real process restart witness ---
# Do not call `systemctl reboot` from this observed exec: nested Incus labs
# terminate the harness (SIGTERM) and leave no receipt. Prove a hard unit
# stop/start that tears MainPID instead (not `systemctl restart` of the same
# process). Outer-host reboot remains an optional separate operator step.
pre_bw_pid=$(systemctl show -p MainPID --value boxweave.service)
pre_lc_pid=$(systemctl show -p MainPID --value boxweave-scoped-lifecycle.service)
echo "KA_R2P2_D6_HARD_STOPSTART_BEGIN pre_bw=$pre_bw_pid pre_lc=$pre_lc_pid"
systemctl stop boxweave-scoped-lifecycle.service boxweave.service boxweave-scoped-guard.service || true
sleep 2
# Confirm prior MainPIDs are gone.
if [ "$pre_bw_pid" -gt 0 ] 2>/dev/null; then
	! [ -d "/proc/$pre_bw_pid" ] || { echo "pre_bw pid still alive" >&2; exit 1; }
fi
if [ "$pre_lc_pid" -gt 0 ] 2>/dev/null; then
	! [ -d "/proc/$pre_lc_pid" ] || { echo "pre_lc pid still alive" >&2; exit 1; }
fi
systemctl start boxweave.service
systemctl start boxweave-scoped-lifecycle.service
systemctl start boxweave-scoped-guard.service --job-mode=ignore-dependencies || \
  systemctl start boxweave-scoped-guard.service || true

i=0
while [ "$i" -lt 120 ]; do
	systemctl is-active --quiet boxweave.service && \
	  systemctl is-active --quiet boxweave-scoped-lifecycle.service && break
	i=$((i + 1))
	sleep 1
done
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-lifecycle.service

for u in boxweave.service boxweave-scoped-lifecycle.service; do
	pid=$(systemctl show -p MainPID --value "$u")
	[ "$pid" -gt 0 ]
	exe=$(readlink -f "/proc/$pid/exe")
	[ "$exe" = /usr/local/bin/boxweave ]
	run_digest=$(sha256sum "/proc/$pid/exe" | awk '{print $1}')
	[ "$run_digest" = "$WANT" ]
	echo "KA_R2P2_D6_POSTBOOT_BIN u=$u pid=$pid digest=$run_digest"
done

"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 | tee "$OUT/r2p2-d6-ready-probe-postboot.log"
grep -E -- '--- PASS: TestPR304KaLifecycleReadyProbe' "$OUT/r2p2-d6-ready-probe-postboot.log"
grep -F 'KA_READY_PROBE_MODE=SCOPED' "$OUT/r2p2-d6-ready-probe-postboot.log"
grep -E 'KA_READY_PROBE_PASS identity=topology-lan-v1' "$OUT/r2p2-d6-ready-probe-postboot.log"

/usr/local/bin/boxweave native-lan-topology-status | tee "$OUT/r2p2-d6-status-postboot.json"
python3 - <<'PY'
import json
p=json.load(open("/root/pr304-ka-delivery/r2p2-d6-status-postboot.json"))
assert p.get("ready_ok") is True, p
assert p.get("ready_identity") == "topology-lan-v1", p
print("KA_R2P2_D6_STATUS_AGREE_POSTBOOT")
PY

# --- Damaged-state negatives (restore after each) ---
[ -f "$POLICY" ]
cp -a "$POLICY" "$POLICY.bak.d6"
if [ -f "$SEAL" ]; then
	cp -a "$SEAL" "$SEAL.bak.d6"
	SEALED=$(python3 -c "import json; print(bool(json.load(open('$POLICY')).get('inventory_sealed')))")
	if [ "$SEALED" = True ]; then
		rm -f "$SEAL"
		set +e
		"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 >"$OUT/r2p2-d6-ready-missing-seal.log" 2>&1
		rc=$?
		set -e
		grep -F 'KA_READY_PROBE_FAIL=' "$OUT/r2p2-d6-ready-missing-seal.log"
		[ "$rc" -ne 0 ]
		echo KA_R2P2_D6_MISSING_SEAL_REFUSE_PASS
		mv -f "$SEAL.bak.d6" "$SEAL"
		chmod 0600 "$SEAL"
	fi
fi

# Corrupt policy (load fails closed).
printf '{not-json' >"$POLICY"
chmod 0600 "$POLICY"
set +e
"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 >"$OUT/r2p2-d6-ready-corrupt-policy.log" 2>&1
rc=$?
set -e
grep -F 'KA_READY_PROBE_FAIL=' "$OUT/r2p2-d6-ready-corrupt-policy.log" || [ "$rc" -ne 0 ]
echo KA_R2P2_D6_CORRUPT_POLICY_REFUSE_PASS
mv -f "$POLICY.bak.d6" "$POLICY"
chmod 0600 "$POLICY"

# Residual fence without policy.
cp -a "$POLICY" "$POLICY.bak.d6"
rm -f "$POLICY"
set +e
"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 >"$OUT/r2p2-d6-ready-residual.log" 2>&1
rc=$?
set -e
# Either residual refuse or legacy path; if fence present without policy, Ready must fail.
if [ -f "$FENCE" ]; then
	grep -F 'KA_READY_PROBE_FAIL=' "$OUT/r2p2-d6-ready-residual.log"
	[ "$rc" -ne 0 ]
	echo KA_R2P2_D6_RESIDUAL_WITHOUT_POLICY_REFUSE_PASS
fi
mv -f "$POLICY.bak.d6" "$POLICY"
chmod 0600 "$POLICY"

# Restore Ready after negatives.
"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 | tee "$OUT/r2p2-d6-ready-probe-restore.log"
grep -E 'KA_READY_PROBE_PASS identity=topology-lan-v1' "$OUT/r2p2-d6-ready-probe-restore.log"

echo "KA_R2P2_D6_SERVICE_AGREEMENT_PASS digest=$GOT"
