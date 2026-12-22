#!/bin/sh
# Upgrade a stopped populated or empty v1.7.1 lab to a reviewed LAN candidate.
# Usage: $0 --exact-v171-lab CANDDIR EXPECTED_SHA
set -eu

if [ "$#" -ne 3 ] || [ "$1" != "--exact-v171-lab" ]; then
  echo "usage: $0 --exact-v171-lab CANDDIR EXPECTED_SHA" >&2
  exit 2
fi

CAND=$2
EXPECT=$3
test "$(id -u)" = 0
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "$EXPECT"
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
/usr/local/bin/boxweave build-info | grep -q '05448a92d4e7e9566dc49215b4142c944ef205e5'
PROJECT=user-1001
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
running=$(incus list --project "$PROJECT" --format csv -c ns | awk -F, '$2=="RUNNING"{print}' || true)
if [ -n "$running" ]; then
  echo "boxes still running: $running" >&2
  exit 1
fi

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

/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables | grep -q 'bw_lan_'
test -e /var/lib/boxweave/scoped/lan-boundary.json
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$EXPECT"
incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
  test -n "$name" || continue
  incus start "$name" --project "$PROJECT" || true
done
echo "PR333_V171_TO_CANDIDATE=PASS"
