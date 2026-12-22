#!/bin/sh
# Import the default Ubuntu image alias into an owned nested lab Project.
# Does not create Boxes or change network policy.
set -eu

if [ "${1:-}" != "--exact-nested-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-nested-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
PROJECT=user-1001
incus project show "$PROJECT" >/dev/null
if incus image info boxweave-ubuntu-24.04 --project "$PROJECT" >/dev/null 2>&1; then
  echo "PR333_DEFAULT_IMAGE=REUSED"
  incus image info boxweave-ubuntu-24.04 --project "$PROJECT" | awk '/Fingerprint:/{print}'
  exit 0
fi
incus image copy images:ubuntu/24.04 local: --target-project "$PROJECT" --alias boxweave-ubuntu-24.04
incus image info boxweave-ubuntu-24.04 --project "$PROJECT" | awk '/Fingerprint:/{print}'
echo "PR333_DEFAULT_IMAGE=PASS"
