#!/bin/sh
# Launch one nested enforcing child on the fresh A7 recursion parent.
# Does not install Incus in the child or change AppArmor.
set -eu

if [ "${1:-}" != "--exact-fresh-parent" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-fresh-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
PROJECT=user-1001
CHILD=pr333-d1f5-a7c

echo "PARENT_PID1"
cat /proc/1/attr/current
incus --project "$PROJECT" image info boxweave-ubuntu-24.04 >/dev/null
if incus --project "$PROJECT" info "$CHILD" >/dev/null 2>&1; then
  echo "CHILD_EXISTS"
else
  incus --project "$PROJECT" launch boxweave-ubuntu-24.04 "$CHILD" \
    -c security.nesting=true \
    -c boot.autostart=false \
    -c limits.cpu=2 \
    -c limits.memory=4096MiB
fi
echo "CHILD_WAIT"
i=0
while [ "$i" -lt 60 ]; do
  if incus --project "$PROJECT" exec "$CHILD" -- true >/dev/null 2>&1; then
    break
  fi
  i=$((i + 1))
  sleep 2
done
incus --project "$PROJECT" exec "$CHILD" -- true
echo "CHILD_CONFIG"
incus --project "$PROJECT" config show "$CHILD" --expanded
echo "CHILD_PID1"
incus --project "$PROJECT" exec "$CHILD" -- cat /proc/1/attr/current
echo "CHILD_ADDR"
incus --project "$PROJECT" exec "$CHILD" -- ip -br addr
echo "PR333_A7_LAUNCH_CHILD=PASS"
