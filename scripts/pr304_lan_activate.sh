#!/bin/sh
# P2.3 nested-lab activate + boot restore. Only on the disposable Incus
# fixture with production-shaped user-* ownership. Leaves topology policy
# and group markers installed for later P3 acceptance.
# Usage: pr304_lan_activate.sh --exact-fixture /path/to/install.test
set -eu
[ "$#" -eq 2 ] || exit 2
[ "$1" = --exact-fixture ] || exit 2
binary=$(realpath "$2")
[ -x "$binary" ] || exit 2
[ "$(id -u)" -eq 0 ] || exit 2

PROJECT=user-0
BRIDGE=pr304-own
UPLINK=eth0
ORIGINAL=a1b2c3d4e5f60718293a4b5c6d7e8f90
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1

[ "$(incus network get "$BRIDGE" ipv4.address)" = 10.83.0.1/24 ]
[ "$(incus network get pr304-other ipv4.address)" = 198.19.55.1/24 ]

# Durable policy must be absent for a fresh activate.
if [ -e "$JOURNAL/installed-policy-v1.json" ]; then
	echo "installed LAN policy already present; refuse activate" >&2
	exit 1
fi

# Ensure journal parent exists as root-private maintenance.
install -d -m 0700 /var/lib/boxweave
install -d -m 0700 /var/lib/boxweave/maintenance

# Remount owned workload under production-shaped user-0 Project.
# Keep foreign Project pr304-foreign as the independent negative boundary.
if ! incus project list -f csv -c n | grep -Fx "$PROJECT" >/dev/null; then
	incus project create "$PROJECT" \
		-c features.networks=false \
		-c features.profiles=false \
		-c features.images=false
fi

# Stop/delete prior owned instances in the P1 project if still present.
if incus project list -f csv -c n | grep -Fx pr304-owner >/dev/null; then
	incus list --project pr304-owner -f csv -c n 2>/dev/null | while IFS= read -r name; do
		[ -n "$name" ] || continue
		incus stop "$name" --project pr304-owner --force 2>/dev/null || true
		incus delete "$name" --project pr304-owner --force
	done
fi

have() {
	incus list --project "$PROJECT" -f csv -c n 2>/dev/null | grep -Fx "$1" >/dev/null
}

if ! have running; then
	incus init pr304-alpine running --project "$PROJECT" --network "$BRIDGE"
	incus config device set running eth0 ipv4.address=10.83.0.10 ipv6.address=fd83::10 --project "$PROJECT"
	incus start running --project "$PROJECT"
fi
if ! have stopped; then
	incus init pr304-alpine stopped --project "$PROJECT" --network "$BRIDGE"
	incus config device set stopped eth0 ipv4.address=10.83.0.11 ipv6.address=fd83::11 --project "$PROJECT"
fi

# Exact reviewed owner bridge and relative uplink markers (P1.3b contract).
python3 - <<'PY'
import json, subprocess
links = json.loads(subprocess.check_output(["ip", "-j", "-d", "link", "show"]))
assert all(x["group"] not in ("31415", "31416") for x in links)
assert {x["ifname"]: x["group"] for x in links if x["ifname"] in ("pr304-own", "eth0")} == {
    "pr304-own": "default",
    "eth0": "default",
}
PY
ip link set dev pr304-own group 31415
ip link set dev eth0 group 31416

export BOXWEAVE_PR304_LAN_ACTIVATE=1
export BOXWEAVE_PR304_LAN_PROJECT="$PROJECT"
export BOXWEAVE_PR304_LAN_BRIDGE="$BRIDGE"
export BOXWEAVE_PR304_LAN_UPLINK="$UPLINK"
export BOXWEAVE_PR304_LAN_ORIGINAL="$ORIGINAL"

"$binary" -test.run '^TestPR304P23NativeActivateBoot$' -test.v -test.count=1
echo P23_NESTED_ACTIVATE_BOOT_PASS
