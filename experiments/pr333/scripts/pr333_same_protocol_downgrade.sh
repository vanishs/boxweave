#!/bin/sh
# Same-protocol LAN downgrade to a reviewed older scoped-lan-v1 candidate.
# Usage: $0 --exact-lan-lab WRAPPERDIR TARGETDIR EXPECTED_SHA EXPECTED_VERSION
set -eu

if [ "$#" -ne 5 ] || [ "$1" != "--exact-lan-lab" ]; then
  echo "usage: $0 --exact-lan-lab WRAPPERDIR TARGETDIR EXPECTED_SHA EXPECTED_VERSION" >&2
  exit 2
fi

WRAP=$2
TARGET=$3
EXPECT=$4
VERSION=$5
test "$(id -u)" = 0
test -x "$WRAP/install.sh"
test -x "$TARGET/boxweave"
SHA=$(sha256sum "$TARGET/boxweave" | awk '{print $1}')
test "$SHA" = "$EXPECT"
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
PROJECT=user-1001
BEFORE=$(cat /var/lib/boxweave/scoped/lan-boundary.json)

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
nft list tables

PLAN=$("$WRAP/install.sh" --downgrade --plan --local-binary "$TARGET/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$WRAP/install.sh" --downgrade --apply --project "$PROJECT" \
  --local-binary "$TARGET/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$EXPECT"
/usr/local/bin/boxweave build-info | grep -q "\"version\":\"$VERSION\""
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
nft list tables | grep -q 'bw_lan_'
AFTER=$(cat /var/lib/boxweave/scoped/lan-boundary.json)
test "$BEFORE" = "$AFTER"
echo "PR333_SAME_PROTOCOL_DOWNGRADE=PASS"
