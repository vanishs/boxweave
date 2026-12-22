#!/bin/sh
# Resume a held original empty LAN hop using the recorded review.
# Does not pass LAN flags. Does not start a new upgrade.
# Usage: $0 --exact-held-empty-lab REVIEW EXPECTED_BINARY EXPECTED_VERSION
set -eu

if [ "${1:-}" != "--exact-held-empty-lab" ] || [ "$#" -ne 4 ]; then
  echo "usage: $0 --exact-held-empty-lab REVIEW EXPECTED_BINARY EXPECTED_VERSION" >&2
  exit 2
fi

REVIEW=$2
EXPECT=$3
VERSION=$4
WRAPPER=/root/pr333/candidate/install.sh
test "$(id -u)" = 0
test -x "$WRAPPER"
test "${#REVIEW}" -eq 64
test "${#EXPECT}" -eq 64
test "$(sha256sum /root/pr333/candidate/boxweave | awk '{print $1}')" = 95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65

echo "STATUS_BEFORE_RESUME"
"$WRAPPER" --upgrade-status
HOST=$("$WRAPPER" --upgrade-status | awk -F= '/^host_machine_id_sha256=/{print $2}')
test "${#HOST}" -eq 64
PHASE=$("$WRAPPER" --upgrade-status | python3 -c 'import json,sys
text=sys.stdin.read()
for line in text.splitlines():
    line=line.strip()
    if line.startswith("{") and "phase" in line:
        print(json.loads(line).get("phase",""))
        break
')
echo "PHASE_BEFORE_RESUME $PHASE"
test -n "$PHASE"
test "$PHASE" != "IDLE"

"$WRAPPER" --upgrade-resume --project user-1001 \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "STATUS_AFTER_RESUME"
"$WRAPPER" --upgrade-status
/usr/local/bin/boxweave build-info
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$EXPECT"
/usr/local/bin/boxweave build-info | grep -q "\"version\":\"$VERSION\""
echo "PR333_A9_RESUME_HELD=PASS review=$REVIEW version=$VERSION"
