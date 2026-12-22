#!/bin/sh
# Stop populated Boxes but leave boot.autostart enabled, then require
# conversion refusal before writes.
# Usage: $0 --exact-v171-populated-lab CANDDIR EXPECTED_SHA
set -eu

if [ "$#" -ne 3 ] || [ "$1" != "--exact-v171-populated-lab" ]; then
  echo "usage: $0 --exact-v171-populated-lab CANDDIR EXPECTED_SHA" >&2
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
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
PROJECT=user-1001
BEFORE=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')

incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
  test -n "$name" || continue
  incus config set "$name" --project "$PROJECT" boot.autostart true
  state=$(incus info "$name" --project "$PROJECT" | awk '/^Status:/{print $2}')
  if [ "$state" = "RUNNING" ]; then
    incus stop "$name" --project "$PROJECT"
  fi
done

echo "STOPPED_AUTOSTART_ON"
incus list --project "$PROJECT" --format csv -c ns
running=$(incus list --project "$PROJECT" --format csv -c ns | awk -F, '$2=="RUNNING"{print}' || true)
if [ -n "$running" ]; then
  echo "boxes still running: $running" >&2
  exit 1
fi
auto=$(incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
  test -n "$name" || continue
  incus config get "$name" --project "$PROJECT" boot.autostart
done | grep -c true || true)
if [ "$auto" -eq 0 ]; then
  echo "expected autostart still enabled" >&2
  exit 1
fi

set +e
out=$("$CAND/install.sh" --upgrade --plan --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" 2>&1)
rc=$?
set -e
echo "PLAN_RC=$rc"
printf '%s\n' "$out" | tail -n 40
NOW=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
test "$NOW" = "$BEFORE"
if [ "$rc" -eq 0 ]; then
  echo "PLAN_UNEXPECTED_SUCCESS"
  HOST=$(printf '%s\n' "$out" | awk -F= '/^host_machine_id_sha256=/{print $2}')
  REVIEW=$(printf '%s\n' "$out" | awk -F= '/^upgrade_review_sha256=/{print $2}')
  set +e
  apply=$("$CAND/install.sh" --upgrade --apply --project "$PROJECT" \
    --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
    --local-binary "$CAND/boxweave" --sha256 "$SHA" \
    --confirm-host-sha256 "$HOST" \
    --upgrade-review-sha256 "$REVIEW" 2>&1)
  arc=$?
  set -e
  echo "APPLY_RC=$arc"
  printf '%s\n' "$apply" | tail -n 40
  NOW=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
  test "$NOW" = "$BEFORE"
  if [ "$arc" -eq 0 ]; then
    echo "PR333_A9_AUTOSTART_REFUSAL=FAIL apply succeeded"
    exit 1
  fi
fi
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
echo "PR333_A9_AUTOSTART_REFUSAL=PASS"
