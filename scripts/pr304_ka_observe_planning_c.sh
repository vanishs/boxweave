#!/bin/sh
# Ka experiment C1 (single scan): narrow Ready + 2N cached compiles.
# Does not prove the historical second observation is redundant under drift.
# Usage: pr304_ka_observe_planning_c.sh --exact-product-lab /path/to/install.test [N]
set -eu
[ "$#" -ge 2 ] && [ "$#" -le 3 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
BIN=$(realpath "$2")
N=${3:-2}
[ -x "$BIN" ]
[ "$(id -u)" -eq 0 ]
case "$N" in
2|8) ;;
*) echo "N must be 2 or 8" >&2; exit 2 ;;
esac
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ -f "$JOURNAL/installed-policy-v1.json" ]

export BOXWEAVE_PR304_LAN_OBSERVE_PLANNING=1
export BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1
export BOXWEAVE_PR304_LAN_OBSERVE_N=$N

"$BIN" -test.run '^TestPR304KaLANObservePlanningC$' -test.v -test.count=1
echo "KA_OBSERVE_PLANNING_C_SCRIPT_PASS n=$N"
