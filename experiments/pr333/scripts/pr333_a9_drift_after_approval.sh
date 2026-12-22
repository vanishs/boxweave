#!/bin/sh
# PR #333 A9: change one LAN input after approval and require refusal
# before further conversion effects. Requires an empty v1.7.1 lab.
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
test -z "$(incus list --project user-1001 --format csv -c n)"
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
BEFORE=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')

PLAN=$("$CAND/install.sh" --upgrade --plan --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

set +e
OUT=$("$CAND/install.sh" --upgrade --apply --project user-1001 \
  --lan-uplink "$UPLINK" --lan-protected "10.249.1.0/24" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW" 2>&1)
RC=$?
set -e
echo "A9_DRIFT_RC=$RC"
printf '%s\n' "$OUT" | tail -n 30
NOW=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
test "$NOW" = "$BEFORE"
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
if nft list tables | grep -q 'bw_lan_'; then
  echo "LAN table appeared after drifted approval" >&2
  exit 1
fi
if [ "$RC" -eq 0 ]; then
  echo "drifted LAN approval unexpectedly succeeded" >&2
  exit 1
fi
echo "PR333_A9_DRIFT_AFTER_APPROVAL=PASS"
