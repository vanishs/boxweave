#!/bin/sh
# Empty v1.7.1 -> LAN candidate upgrade using the newer wrapper.
# Usage: $0 --exact-empty-v171-lab CANDDIR EXPECTED_SHA
set -eu

if [ "$#" -ne 3 ] || [ "$1" != "--exact-empty-v171-lab" ]; then
  echo "usage: $0 --exact-empty-v171-lab CANDDIR EXPECTED_SHA" >&2
  exit 2
fi

CAND=$2
EXPECT=$3
test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "$EXPECT"
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
/usr/local/bin/boxweave build-info | grep -q '05448a92d4e7e9566dc49215b4142c944ef205e5'
test -z "$(incus list --project user-1001 --format csv -c n)"
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
PROJECT=user-1001

echo "INVENTORY_BEFORE"
nft list tables || true
/usr/local/bin/boxweave build-info

PLAN=$("$CAND/install.sh" --upgrade --plan --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --upgrade --apply --project "$PROJECT" \
  --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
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
test -e /var/lib/boxweave/scoped/lan-boundary.json
echo "PR333_EMPTY_V171_TO_CANDIDATE=PASS"
