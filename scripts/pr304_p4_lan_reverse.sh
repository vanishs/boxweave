#!/bin/sh
# P4.3 reverse topology→legacy on a disposable nested lab.
# Requires: topology-lan-v1 installed, root, reviewed uplink markers, stopped Boxes.
# Usage: pr304_p4_lan_reverse.sh --exact-product-lab /path/to/install.test
set -eu
[ "$#" -eq 2 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
binary=$(realpath "$2")
[ -x "$binary" ] || exit 2
[ "$(id -u)" -eq 0 ] || exit 2

PROJECT="user-$(id -u boxweave)"
BRIDGE="incusbr-$(id -u boxweave)"
UPLINK=eth0
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1

[ "$(getent passwd boxweave)" ]
systemctl is-active --quiet boxweave.service
[ -e "$JOURNAL/installed-policy-v1.json" ] || {
	echo "installed LAN policy absent; refuse reverse" >&2
	exit 1
}

# Exact reviewed owner bridge and relative uplink markers (must still be set).
python3 - <<PY
import json, subprocess
links = json.loads(subprocess.check_output(["ip", "-j", "-d", "link", "show"]))
got = {x["ifname"]: x["group"] for x in links if x["ifname"] in {"$BRIDGE", "$UPLINK"}}
assert got.get("$BRIDGE") == "31415", got
assert got.get("$UPLINK") == "31416", got
PY

export BOXWEAVE_PR304_LAN_REVERSE=1
export BOXWEAVE_PR304_LAN_PROJECT="$PROJECT"
export BOXWEAVE_PR304_LAN_BRIDGE="$BRIDGE"

"$binary" -test.run '^TestPR304P43NativeMigrateReverse$' -test.v -test.count=1
echo P4_LAN_MIGRATE_REVERSE_PASS
