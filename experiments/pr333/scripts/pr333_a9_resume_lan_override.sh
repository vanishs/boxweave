#!/bin/sh
# Prove a LAN override on upgrade-resume is refused and the original
# coordinator receipt bytes stay unchanged. Usage:
#   $0 --exact-lan-lab WRAPPER REVIEW_SHA
# Requires an existing in-progress original. Does not start a new upgrade.
set -eu

if [ "$#" -ne 3 ] || [ "$1" != "--exact-lan-lab" ]; then
  echo "usage: $0 --exact-lan-lab WRAPPER REVIEW_SHA" >&2
  exit 2
fi

WRAPPER=$2
REVIEW=$3
test "$(id -u)" = 0
test -x "$WRAPPER"
test "${#REVIEW}" -eq 64
RECEIPT=/var/lib/boxweave/upgrade/boxweave-forward-upgrade-v1.json
test -f "$RECEIPT"
BEFORE=$(sha256sum "$RECEIPT" | awk '{print $1}')
HOST=$("$WRAPPER" --upgrade-status | awk -F= '/^host_machine_id_sha256=/{print $2}')
test "${#HOST}" -eq 64

set +e
OUT=$("$WRAPPER" --upgrade-resume --project user-1001 \
  --confirm-host-sha256 "$HOST" --upgrade-review-sha256 "$REVIEW" \
  --lan-uplink eth0 2>&1)
RC=$?
set -e
printf '%s\n' "$OUT"
test "$RC" -ne 0
printf '%s\n' "$OUT" | grep -Eq 'does not select a new candidate|UPGRADE_RESUME_LAN_OVERRIDE_REFUSED|flag provided but not defined'
AFTER=$(sha256sum "$RECEIPT" | awk '{print $1}')
test "$BEFORE" = "$AFTER"
echo "PR333_RESUME_LAN_OVERRIDE=PASS receipt=$BEFORE"
