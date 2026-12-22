#!/bin/sh
# PR #333 A9 refusals before v1.7.1 -> LAN candidate conversion writes.
# Usage: $0 --exact-v171-lab CANDDIR EXPECTED_SHA
# Requires a populated or empty v1.7.1 lab. Does not complete a successful upgrade.
set -eu

if [ "$#" -ne 3 ] || [ "$1" != "--exact-v171-lab" ]; then
  echo "usage: $0 --exact-v171-lab CANDDIR EXPECTED_SHA" >&2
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
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
BEFORE=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
fail=0

refuse() {
  name=$1
  shift
  set +e
  out=$("$@" 2>&1)
  rc=$?
  set -e
  echo "CASE=$name rc=$rc"
  echo "$out" | tail -n 25
  NOW=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
  if [ "$rc" -eq 0 ]; then
    echo "FAIL $name unexpectedly succeeded"
    fail=1
  elif [ "$NOW" != "$BEFORE" ]; then
    echo "FAIL $name changed installed binary"
    fail=1
  else
    echo "PASS $name refused"
  fi
}

refuse missing-uplink \
  "$CAND/install.sh" --upgrade --plan --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA"

refuse stale-upgrade-digest \
  "$CAND/install.sh" --upgrade --apply --project user-1001 \
  --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 0000000000000000000000000000000000000000000000000000000000000000 \
  --upgrade-review-sha256 1111111111111111111111111111111111111111111111111111111111111111

refuse old-wrapper \
  /root/pr333/v171/install.sh --upgrade --plan \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --lan-uplink "$UPLINK" --lan-protected "$PROTECTED"

if [ "$fail" -ne 0 ]; then
  echo "PR333_A9_UPGRADE_REFUSALS=FAIL"
  exit 1
fi
echo "PR333_A9_UPGRADE_REFUSALS=PASS"
