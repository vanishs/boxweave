#!/usr/bin/env bash
# R2-P5 interrupt/recovery on an activated topology-lan-v1 product lab.
# Runs P7.1/P7.2 interrupt+boot, then optional P7.3 recovery/retire when
# pre-upgrade snapshot + migrate/reverse helpers are present.
# Usage: pr304_r2p5_interrupt_recovery.sh --exact-product-lab <install.test>
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 2 ]]
[[ $(id -u) == 0 ]]
TESTBIN=$(realpath "$2")
[[ -x $TESTBIN ]]

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -x "$SCRIPT_DIR/pr304_r2p5_interrupt_live.sh"

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
POLICY=$JOURNAL/installed-policy-v1.json
[[ -f $POLICY ]]
systemctl is-active --quiet boxweave.service
IDENTITY=$(python3 -c "import json; print(json.load(open('$POLICY'))['identity'])")
[[ $IDENTITY == topology-lan-v1 ]]
echo "R2P5_PREFLIGHT_IDENTITY=$IDENTITY"

# Prefer live product-path interrupt/boot/tamper (no install.test unit fixture
# sensitivity to host MAC/group state). Optionally also run P7 unit+live when
# BOXWEAVE_PR304_R2P5_P7_UNITS=1 and install.test is current.
"$SCRIPT_DIR/pr304_r2p5_interrupt_live.sh" --exact-product-lab
echo R2P5_INTERRUPT_LIVE_PASS

if [[ ${BOXWEAVE_PR304_R2P5_P7_UNITS:-0} == 1 && -x $SCRIPT_DIR/pr304_p7_interrupt_boot.sh ]]; then
	"$SCRIPT_DIR/pr304_p7_interrupt_boot.sh" --exact-product-lab "$TESTBIN"
	echo R2P5_INTERRUPT_BOOT_UNITS_PASS
fi

STATUS=$(sudo /usr/local/bin/boxweave native-lan-topology-status)
echo "R2P5_POST_INTERRUPT_STATUS=$STATUS"
python3 -c "import json,sys; s=json.loads(sys.argv[1]); assert s.get('ready_ok') is True; assert s.get('ready_identity')=='topology-lan-v1'" "$STATUS"

PRE=${BOXWEAVE_PR304_P42_PRE:-/root/pr304-p4/p42-pre-upgrade.json}
if [[ -f $PRE && -x $SCRIPT_DIR/pr304_p7_recovery_retire.sh && -x $SCRIPT_DIR/pr304_p4_lan_reverse.sh && -x $SCRIPT_DIR/pr304_p4_lan_migrate.sh ]]; then
	"$SCRIPT_DIR/pr304_p7_recovery_retire.sh" --exact-product-lab "$TESTBIN"
	echo R2P5_RECOVERY_RETIRE_PASS
	STATUS2=$(sudo /usr/local/bin/boxweave native-lan-topology-status)
	echo "R2P5_POST_RECOVERY_STATUS=$STATUS2"
	python3 -c "import json,sys; s=json.loads(sys.argv[1]); assert s.get('ready_ok') is True; assert s.get('ready_identity')=='topology-lan-v1'" "$STATUS2"
else
	echo "R2P5_RECOVERY_RETIRE_SKIPPED missing_pre_or_helpers pre=$PRE"
fi

echo KA_R2P5_INTERRUPT_RECOVERY_SCRIPT_PASS
