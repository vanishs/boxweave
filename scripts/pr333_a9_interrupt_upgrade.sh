#!/bin/sh
# PR #333 A9 interrupt a reviewed same-protocol or release upgrade/downgrade,
# then resume only the original. Usage:
#   $0 --exact-empty-lan-lab PLAN_ARGS...
# PLAN_ARGS are the exact --upgrade/--downgrade plan/apply flags except mode.
# Status and resume use only the original receipt, as documented.
set -eu

if [ "$#" -lt 2 ] || [ "$1" != "--exact-empty-lan-lab" ]; then
  echo "usage: $0 --exact-empty-lan-lab WRAPPER PLAN_OR_APPLY_ARGS..." >&2
  exit 2
fi
shift
WRAPPER=$1
shift
test "$(id -u)" = 0
test -x "$WRAPPER"
test -x /usr/local/bin/boxweave
PROJECT=user-1001
BEFORE_SHA=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
BEFORE_INFO=$(/usr/local/bin/boxweave build-info)

echo "INVENTORY_BEFORE"
printf '%s\n' "$BEFORE_INFO"
echo "$BEFORE_SHA"

PLAN=$("$WRAPPER" --plan "$@")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

echo "APPLY_THEN_INTERRUPT"
setsid "$WRAPPER" --apply --project "$PROJECT" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW" \
  "$@" >/tmp/pr333-a9-apply.log 2>/tmp/pr333-a9-apply.err &
PID=$!
# Wait until the original receipt exists, then interrupt the whole apply group.
i=0
INTERRUPTED=0
while [ "$i" -lt 80 ]; do
  if "$WRAPPER" --upgrade-status >/tmp/pr333-a9-upgrade-status.txt 2>/tmp/pr333-a9-upgrade-status.err; then
    if grep -Eq 'DRAINING|ACTIVATING|VERIFYING|HANDOFF|STAGED|SEALED|MIGRATING|STARTING' /tmp/pr333-a9-upgrade-status.txt /tmp/pr333-a9-upgrade-status.err; then
      echo "INTERRUPT_STATUS"
      cat /tmp/pr333-a9-upgrade-status.txt /tmp/pr333-a9-upgrade-status.err
      kill -TERM -- "-$PID" 2>/dev/null || kill -TERM "$PID" 2>/dev/null || true
      sleep 0.2
      kill -KILL -- "-$PID" 2>/dev/null || kill -KILL "$PID" 2>/dev/null || true
      wait "$PID" 2>/dev/null || true
      INTERRUPTED=1
      break
    fi
  fi
  if ! kill -0 "$PID" 2>/dev/null; then
    wait "$PID" || true
    echo "apply exited before interrupt window" >&2
    cat /tmp/pr333-a9-apply.log /tmp/pr333-a9-apply.err >&2 || true
    "$WRAPPER" --upgrade-status || true
    exit 1
  fi
  i=$((i + 1))
  sleep 0.25
done
if [ "$INTERRUPTED" -ne 1 ]; then
  echo "interrupt window missed; leaving original apply running" >&2
  wait "$PID" || true
  exit 1
fi
if kill -0 "$PID" 2>/dev/null; then
  echo "original apply still running after interrupt" >&2
  exit 1
fi

echo "STATUS_AFTER_INTERRUPT"
"$WRAPPER" --upgrade-status >/tmp/pr333-a9-upgrade-status.txt 2>/tmp/pr333-a9-upgrade-status.err || true
cat /tmp/pr333-a9-upgrade-status.txt /tmp/pr333-a9-upgrade-status.err
if grep -q '"phase": "IDLE"' /tmp/pr333-a9-upgrade-status.txt /tmp/pr333-a9-upgrade-status.err; then
  echo "original transaction completed; interrupt did not hold" >&2
  cat /tmp/pr333-a9-apply.log /tmp/pr333-a9-apply.err >&2 || true
  exit 1
fi
echo "RESUME_ORIGINAL"
"$WRAPPER" --upgrade-resume --project "$PROJECT" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
echo "PR333_A9_INTERRUPT_RESUME=PASS"
