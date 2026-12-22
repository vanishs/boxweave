#!/bin/sh
# Stop populated v1.7.1 Boxes and disable autostart before LAN conversion.
set -eu

if [ "${1:-}" != "--exact-v171-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-v171-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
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
incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
  test -n "$name" || continue
  auto=$(incus config get "$name" --project "$PROJECT" boot.autostart || true)
  if [ "$auto" = "true" ]; then
    echo "autostart still enabled on $name" >&2
    exit 1
  fi
done
echo "PR333_A9_POPULATED_PREPARE=PASS"
