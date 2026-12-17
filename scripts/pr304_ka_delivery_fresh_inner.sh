#!/bin/sh
# Ka delivery: nested-host fresh install of an exact local candidate, then
# pre-activate observe. No topology activate/migrate.
# Usage:
#   pr304_ka_delivery_fresh_inner.sh --exact-nesting-host \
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
test -f "$SCRIPT_DIR/pr304_p6_nested_inner_install.sh"
test -f "$SCRIPT_DIR/pr304_ka_delivery_observe.py"
test -f "$SCRIPT_DIR/mcp_testkit.py"

# Incus + nested host prep (no BoxWeave yet).
if ! command -v incus >/dev/null 2>&1; then
	bash "$SCRIPT_DIR/pr304_p6_nested_inner_host_setup.sh" --exact-nesting-host
fi
bash "$SCRIPT_DIR/pr304_p6_nested_inner_install.sh" --exact-nesting-host \
	"$WRAPPER" "$CANDIDATE" "$SHA"

systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
[ ! -e "$JOURNAL/installed-policy-v1.json" ]

# Token for observe MCP create/delete of a disposable probe Box.
tokdir=$(mktemp -d /tmp/pr304-ka-fresh-tok.XXXXXX)
tokfile=$tokdir/token
cleanup() { rm -rf "$tokdir"; }
trap cleanup EXIT
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 45m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"

export PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}"
python3 "$SCRIPT_DIR/pr304_ka_delivery_observe.py" "$tokfile" fresh-candidate

# Re-assert no accidental activate during observe.
[ ! -e "$JOURNAL/installed-policy-v1.json" ]
echo KA_FRESH_DELIVERY_INNER_PASS
