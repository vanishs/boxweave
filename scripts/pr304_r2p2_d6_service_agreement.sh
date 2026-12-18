#!/bin/sh
# R2P2-D6: boot + both services agree on Ready after candidate install.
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

install -o root -g root -m 0755 "$BWBIN" /usr/local/bin/boxweave
systemctl restart boxweave.service boxweave-scoped-lifecycle.service
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-lifecycle.service

GOT=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
[ "$GOT" = "$WANT" ]

# Both units must ExecStart the same installed binary path.
for u in boxweave.service boxweave-scoped-lifecycle.service; do
	systemctl show -p ExecStart "$u" | grep -F '/usr/local/bin/boxweave'
done

# Affirmative SCOPED Ready via shared Ready path (same binary both services).
export BOXWEAVE_PR304_LAN_READY_PROBE=1
"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 | tee "$OUT/r2p2-d6-ready-probe.log"
grep -E -- '--- PASS: TestPR304KaLifecycleReadyProbe' "$OUT/r2p2-d6-ready-probe.log"
grep -E 'KA_R2P3_SCOPED_READY_PROBE_PASS|SCOPED' "$OUT/r2p2-d6-ready-probe.log" || \
	grep -E 'MODE=SCOPED|identity=topology-lan-v1' "$OUT/r2p2-d6-ready-probe.log"

# Product status CLI (same Ready observe) must agree on topology identity.
/usr/local/bin/boxweave native-lan-topology-status | tee "$OUT/r2p2-d6-status.json"
python3 - <<'PY'
import json
p=json.load(open("/root/pr304-ka-delivery/r2p2-d6-status.json"))
assert p.get("ready_ok") is True, p
assert p.get("ready_identity") == "topology-lan-v1", p
assert p.get("policy_present") is True, p
print("KA_R2P2_D6_STATUS_AGREE")
PY

echo "KA_R2P2_D6_SERVICE_AGREEMENT_PASS digest=$GOT"
