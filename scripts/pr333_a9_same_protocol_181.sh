#!/bin/sh
# Same-protocol LAN upgrade from installed 1.8.0 scoped-lan-v1 to lab 1.8.1.
set -eu

if [ "${1:-}" != "--exact-empty-lan-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-empty-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
CAND=/root/pr333/candidate-5d9f-181
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = 0b69ee939a43b175ee2f372b7cf9cfc8de12d01f60afa6794e77e3f44f03e14d
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
/usr/local/bin/boxweave build-info | grep -q '"version":"1.8.0"'
test -z "$(incus list --project user-1001 --format csv -c n)"
PROJECT=user-1001
BEFORE=$(cat /var/lib/boxweave/scoped/lan-boundary.json)

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
nft list tables

PLAN=$("$CAND/install.sh" --upgrade --plan --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --upgrade --apply --project "$PROJECT" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables
/usr/local/bin/boxweave build-info | grep -q '"version":"1.8.1"'
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
nft list tables | grep -q 'bw_lan_'
AFTER=$(cat /var/lib/boxweave/scoped/lan-boundary.json)
test "$BEFORE" = "$AFTER"
echo "PR333_A9_SAME_PROTOCOL_UPGRADE=PASS"
