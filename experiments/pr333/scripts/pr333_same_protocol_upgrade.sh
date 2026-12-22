#!/bin/sh
# Same-protocol LAN upgrade to a reviewed candidate directory.
# Usage: $0 --exact-lan-lab CANDDIR EXPECTED_SHA
set -eu

if [ "$#" -ne 3 ] || [ "$1" != "--exact-lan-lab" ]; then
  echo "usage: $0 --exact-lan-lab CANDDIR EXPECTED_SHA" >&2
  exit 2
fi

CAND=$2
EXPECT=$3
test "$(id -u)" = 0
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "$EXPECT"
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
PROJECT=user-1001
BEFORE=$(cat /var/lib/boxweave/scoped/lan-boundary.json)

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
nft list tables

PLAN=$("$CAND/install.sh" --upgrade --plan --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --upgrade --apply --project "$PROJECT" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$EXPECT"
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
nft list tables | grep -q 'bw_lan_'
AFTER=$(cat /var/lib/boxweave/scoped/lan-boundary.json)
test "$BEFORE" = "$AFTER"
echo "PR333_SAME_PROTOCOL_UPGRADE=PASS"
