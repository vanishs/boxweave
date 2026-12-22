#!/bin/sh
# Same-protocol LAN downgrade from lab 1.8.1 back to 1.8.0 scoped-lan-v1.
set -eu

if [ "${1:-}" != "--exact-empty-lan-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-empty-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
CAND=/root/pr333/candidate-5d9f-181
OLD=/root/pr333/candidate-5d9f
test -x "$CAND/install.sh"
test -x "$OLD/boxweave"
SHA=$(sha256sum "$OLD/boxweave" | awk '{print $1}')
test "$SHA" = 7913c07f783081c8374d0ae9aa575f799a485111ae351ea0d0c0d24e4a151a2f
/usr/local/bin/boxweave build-info | grep -q '"version":"1.8.1"'
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
test -z "$(incus list --project user-1001 --format csv -c n)"
PROJECT=user-1001
BEFORE=$(cat /var/lib/boxweave/scoped/lan-boundary.json)

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
nft list tables

PLAN=$("$CAND/install.sh" --downgrade --plan --local-binary "$OLD/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --downgrade --apply --project "$PROJECT" \
  --local-binary "$OLD/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables
/usr/local/bin/boxweave build-info | grep -q '"version":"1.8.0"'
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
nft list tables | grep -q 'bw_lan_'
AFTER=$(cat /var/lib/boxweave/scoped/lan-boundary.json)
test "$BEFORE" = "$AFTER"
echo "PR333_A9_SAME_PROTOCOL_DOWNGRADE=PASS"
