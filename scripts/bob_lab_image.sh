#!/bin/sh
# Import or reuse the default Ubuntu image alias in an owned nested Project.
# Does not create Boxes or change network policy.
set -eu

if [ "${1:-}" != "--exact-nested-lab" ] || [ "$#" -ne 2 ]; then
  echo "usage: $0 --exact-nested-lab PROJECT" >&2
  exit 2
fi

PROJECT=$2
[ "$(id -u)" = 0 ] || { echo "root required" >&2; exit 1; }
case "$PROJECT" in
  default|user-[0-9]*) ;;
  *) echo "unsupported project name" >&2; exit 2 ;;
esac

incus project show "$PROJECT" >/dev/null || { echo "nested project missing" >&2; exit 1; }
ALIAS=boxweave-ubuntu-24.04
if incus image info "$ALIAS" --project "$PROJECT" >/dev/null 2>&1; then
  echo "BOB_DEFAULT_IMAGE=REUSED project=$PROJECT"
  incus image info "$ALIAS" --project "$PROJECT" | awk '/Fingerprint:/{print}'
  exit 0
fi
incus image copy images:ubuntu/24.04 local: --target-project "$PROJECT" --alias "$ALIAS"
incus image info "$ALIAS" --project "$PROJECT" | awk '/Fingerprint:/{print}'
echo "BOB_DEFAULT_IMAGE=PASS project=$PROJECT"
