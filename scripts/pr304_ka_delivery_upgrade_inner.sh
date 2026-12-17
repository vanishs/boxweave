#!/bin/sh
# Ka delivery: nested-host published v1.7.1 → local candidate upgrade, then
# pre-activate observe. No topology activate/migrate.
# Usage:
#   pr304_ka_delivery_upgrade_inner.sh --exact-nesting-host \
#     /path/to/install.sh /path/to/boxweave <sha256>
set -eu
[ "$#" -eq 4 ] || exit 2
[ "$1" = --exact-nesting-host ] || exit 2
WRAPPER=$(realpath "$2")
CANDIDATE=$(realpath "$3")
SHA=$4
[ -x "$WRAPPER" ] && [ -f "$CANDIDATE" ] && [ "${#SHA}" -eq 64 ]
[ "$(id -u)" -eq 0 ]
[ "$(sha256sum "$CANDIDATE" | awk '{print $1}')" = "$SHA" ]

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/pr304_nested_lab_prepare.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_inner_host_setup.sh"
test -f "$SCRIPT_DIR/pr304_p4_v171_install.sh"
test -f "$SCRIPT_DIR/pr304_ka_upgrade_candidate.sh"
test -f "$SCRIPT_DIR/pr304_ka_delivery_observe.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

if ! command -v incus >/dev/null 2>&1; then
	bash "$SCRIPT_DIR/pr304_p6_nested_inner_host_setup.sh" --exact-nesting-host
fi
bash "$SCRIPT_DIR/pr304_p4_v171_install.sh" --exact-published-v1.7.1
sh "$SCRIPT_DIR/pr304_ka_upgrade_candidate.sh" --exact-product-lab \
	"$WRAPPER" "$CANDIDATE" "$SHA"

systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ ! -e "$JOURNAL/installed-policy-v1.json" ]

tokdir=$(mktemp -d /tmp/pr304-ka-upgrade-tok.XXXXXX)
tokfile=$tokdir/token
cleanup() { rm -rf "$tokdir"; }
trap cleanup EXIT
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 45m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"

export PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}"
python3 "$SCRIPT_DIR/pr304_ka_delivery_observe.py" "$tokfile" upgrade-v171

[ ! -e "$JOURNAL/installed-policy-v1.json" ]
echo KA_UPGRADE_DELIVERY_INNER_PASS
