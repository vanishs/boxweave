#!/bin/sh
# Stop owned populated Boxes and disable autostart before a network conversion.
set -eu

if [ "${1:-}" != "--exact-populated-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-populated-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
PROJECT=user-1001
echo "PREPARE_BEFORE"
incus list --project "$PROJECT" --format csv -c ns
incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
  test -n "$name" || continue
  incus config set "$name" --project "$PROJECT" boot.autostart false
  state=$(incus info "$name" --project "$PROJECT" | awk '/^Status:/{print $2}')
  if [ "$state" = "RUNNING" ]; then
    incus stop "$name" --project "$PROJECT"
  fi
done
echo "PREPARE_AFTER"
incus list --project "$PROJECT" --format csv -c ns
running=$(incus list --project "$PROJECT" --format csv -c ns | awk -F, '$2=="RUNNING"{print}' || true)
if [ -n "$running" ]; then
  echo "boxes still running: $running" >&2
  exit 1
fi
echo "PR333_POPULATED_PREPARE=PASS"
