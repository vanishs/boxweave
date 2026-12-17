#!/bin/sh
# P4 post-upgrade topology migrate on a disposable nested lab.
# Requires: upgraded BoxWeave candidate on user-* / incusbr-*, absent LAN
# policy, root, exact reviewed uplink eth0, and stopped owned Boxes.
# Usage: pr304_p4_lan_migrate.sh --exact-product-lab /path/to/install.test
set -eu
[ "$#" -eq 2 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
binary=$(realpath "$2")
[ -x "$binary" ] || exit 2
[ "$(id -u)" -eq 0 ] || exit 2

PROJECT="user-$(id -u boxweave)"
BRIDGE="incusbr-$(id -u boxweave)"
UPLINK=eth0
# Distinct original per forward effect; override for re-forward after reverse.
ORIGINAL=${BOXWEAVE_PR304_LAN_ORIGINAL:-d1e2f304a5b60718293c4d5e6f708192}
case "$ORIGINAL" in
	*[!0-9a-f]* | "")
		echo "invalid BOXWEAVE_PR304_LAN_ORIGINAL" >&2
		exit 2
		;;
esac
[ "${#ORIGINAL}" -eq 32 ]
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1

[ "$(getent passwd boxweave)" ]
systemctl is-active --quiet boxweave.service
[ "$(incus network get "$BRIDGE" ipv4.nat)" = true ]
[ -e "$JOURNAL/installed-policy-v1.json" ] && {
	echo "installed LAN policy already present; refuse migrate" >&2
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

export BOXWEAVE_PR304_LAN_MIGRATE=1
export BOXWEAVE_PR304_LAN_PROJECT="$PROJECT"
export BOXWEAVE_PR304_LAN_BRIDGE="$BRIDGE"
export BOXWEAVE_PR304_LAN_UPLINK="$UPLINK"
export BOXWEAVE_PR304_LAN_ORIGINAL="$ORIGINAL"

"$binary" -test.run '^TestPR304P42NativeMigrateForward$' -test.v -test.count=1
echo P4_LAN_MIGRATE_FORWARD_PASS
