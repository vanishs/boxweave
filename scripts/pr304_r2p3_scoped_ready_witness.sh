#!/bin/bash
# R2-P3: affirmative SCOPED Ready + running-candidate witness.
# Usage: pr304_r2p3_scoped_ready_witness.sh --exact-product-lab /path/to/install.test
# Refuses: absent binary, skip, no-tests, wrong mode, discarded output, digest mismatch.
set -euo pipefail
[ "$#" -eq 2 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
BIN=$(realpath "$2")
[ -x "$BIN" ]
[ "$(id -u)" -eq 0 ]

OUT_DIR=/root/pr304-ka-delivery
mkdir -p "$OUT_DIR"
WITNESS_OUT=$OUT_DIR/r2p3-scoped-ready-witness.out
NEG_OUT=$OUT_DIR/r2p3-scoped-ready-witness-negative.out
: >"$WITNESS_OUT"
: >"$NEG_OUT"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
POLICY=$JOURNAL/installed-policy-v1.json
SEAL=$JOURNAL/installed-inventory-v1.json
[ -f "$POLICY" ]
[ -f "$SEAL" ]

systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-lifecycle.service

# Both units ExecStart the same /usr/local/bin/boxweave path.
BW=/usr/local/bin/boxweave
[ -x "$BW" ]
BW_SHA=$(sha256sum "$BW" | awk '{print $1}')
BIN_SHA=$(sha256sum "$BIN" | awk '{print $1}')
# install.test need not match boxweave bytes; record both. Service binary must
# be the running candidate (both units share it).
for unit in boxweave.service boxweave-scoped-lifecycle.service; do
	frag=$(systemctl show -p FragmentPath --value "$unit")
	[ -n "$frag" ] && [ -f "$frag" ]
	grep -E '^ExecStart=/usr/local/bin/boxweave( |$)' "$frag" >/dev/null
done
# MainPID executables resolve to the same inode/path digest.
for unit in boxweave.service boxweave-scoped-lifecycle.service; do
	pid=$(systemctl show -p MainPID --value "$unit")
	# oneshot guard has no lasting MainPID; only require lifecycle + serve.
	case "$unit" in
	boxweave.service|boxweave-scoped-lifecycle.service)
		[ -n "$pid" ] && [ "$pid" != "0" ]
		exe=$(readlink -f "/proc/$pid/exe")
		[ "$exe" = "$BW" ] || [ "$(sha256sum "$exe" | awk '{print $1}')" = "$BW_SHA" ]
		;;
	esac
done

python3 - <<'PY' "$POLICY" | tee -a "$WITNESS_OUT"
import json, sys
p = json.load(open(sys.argv[1], encoding="utf-8"))
assert p.get("identity") == "topology-lan-v1", p
assert p.get("table"), p
assert p.get("guard_sha256") and p.get("fence_sha256"), p
assert p.get("inventory_digest") and p.get("review_digest"), p
print("KA_R2P3_WITNESS_POLICY identity=%s table=%s guard=%s fence=%s inv=%s review=%s" % (
    p["identity"], p["table"], p["guard_sha256"][:16], p["fence_sha256"][:16],
    p["inventory_digest"][:16], p["review_digest"][:16]))
PY

echo "KA_R2P3_WITNESS_SERVICE_SHA256=$BW_SHA" | tee -a "$WITNESS_OUT"
echo "KA_R2P3_WITNESS_INSTALL_TEST_SHA256=$BIN_SHA" | tee -a "$WITNESS_OUT"

# Negative control: without READY_PROBE opt-in the named test must SKIP, not PASS.
set +e
env -u BOXWEAVE_PR304_LAN_READY_PROBE -u BOXWEAVE_PR304_LAN_C2 \
	"$BIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 \
	>"$NEG_OUT" 2>&1
neg_rc=$?
set -e
if ! grep -E -- '--- SKIP: TestPR304KaLifecycleReadyProbe' "$NEG_OUT" >/dev/null; then
	echo "negative control: expected SKIP for TestPR304KaLifecycleReadyProbe without opt-in" >&2
	cat "$NEG_OUT" >&2 || true
	exit 3
fi
if grep -E -- 'KA_READY_PROBE_PASS|--- PASS: TestPR304KaLifecycleReadyProbe' "$NEG_OUT" >/dev/null; then
	echo "negative control: PASS without READY_PROBE opt-in" >&2
	exit 3
fi
echo "KA_R2P3_WITNESS_NEGATIVE_SKIP_OK" | tee -a "$WITNESS_OUT"

# Affirmative SCOPED Ready probe (required opt-in; preserve full output).
set +e
(
	export BOXWEAVE_PR304_LAN_READY_PROBE=1
	unset BOXWEAVE_PR304_LAN_C2 || true
	"$BIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1
) >>"$WITNESS_OUT" 2>&1
probe_rc=$?
set -e
if [ "$probe_rc" -ne 0 ]; then
	echo "Ready probe exit=$probe_rc" >&2
	tail -n 80 "$WITNESS_OUT" >&2 || true
	exit 4
fi
grep -E -- '=== RUN   TestPR304KaLifecycleReadyProbe' "$WITNESS_OUT" >/dev/null
grep -E -- '--- PASS: TestPR304KaLifecycleReadyProbe' "$WITNESS_OUT" >/dev/null
# Reject no-tests / skip on the affirmative path.
if grep -E -- '\[no tests to run\]|--- SKIP: TestPR304KaLifecycleReadyProbe' "$WITNESS_OUT" >/dev/null; then
	echo "affirmative probe skipped or no tests" >&2
	exit 5
fi
grep -E -- 'KA_READY_PROBE_MODE=SCOPED' "$WITNESS_OUT" >/dev/null
grep -E -- 'KA_READY_PROBE_PASS identity=topology-lan-v1' "$WITNESS_OUT" >/dev/null

echo "KA_R2P3_SCOPED_READY_WITNESS_PASS service_sha256=$BW_SHA" | tee -a "$WITNESS_OUT"
