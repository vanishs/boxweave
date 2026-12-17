#!/bin/sh
# P3 post-install topology activate on a fresh product nested lab.
# Requires: installed BoxWeave on user-* / incusbr-*, absent LAN policy,
# root, and exact reviewed uplink eth0. Leaves policy + groups installed.
# Usage: pr304_p3_lan_activate.sh --exact-product-lab /path/to/install.test
set -eu
[ "$#" -eq 2 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
binary=$(realpath "$2")
[ -x "$binary" ] || exit 2
[ "$(id -u)" -eq 0 ] || exit 2

PROJECT="user-$(id -u boxweave)"
BRIDGE="incusbr-$(id -u boxweave)"
UPLINK=eth0
ORIGINAL=c0ffee00aabbccddeeff001122334455
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1

[ "$(getent passwd boxweave)" ]
systemctl is-active --quiet boxweave.service
[ "$(incus network get "$BRIDGE" ipv4.nat)" = true ]
[ -e "$JOURNAL/installed-policy-v1.json" ] && {
	echo "installed LAN policy already present; refuse activate" >&2
	exit 1
}

# Exact reviewed owner bridge and relative uplink markers.
python3 - <<PY
import json, subprocess
links = json.loads(subprocess.check_output(["ip", "-j", "-d", "link", "show"]))
names = {"$BRIDGE", "$UPLINK"}
assert all(x["group"] not in ("31415", "31416") for x in links)
got = {x["ifname"]: x["group"] for x in links if x["ifname"] in names}
assert got == {"$BRIDGE": "default", "$UPLINK": "default"}, got
PY
ip link set dev "$BRIDGE" group 31415
ip link set dev "$UPLINK" group 31416

export BOXWEAVE_PR304_LAN_ACTIVATE=1
export BOXWEAVE_PR304_LAN_PROJECT="$PROJECT"
export BOXWEAVE_PR304_LAN_BRIDGE="$BRIDGE"
export BOXWEAVE_PR304_LAN_UPLINK="$UPLINK"
export BOXWEAVE_PR304_LAN_ORIGINAL="$ORIGINAL"

"$binary" -test.run '^TestPR304P23NativeActivateBoot$' -test.v -test.count=1
echo P3_PRODUCT_LAN_ACTIVATE_PASS
