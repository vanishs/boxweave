#!/bin/sh
# Same-protocol LAN candidate upgrade between two scoped-lan-v1 builds.
# Requires an empty installed LAN controller. Does not change LAN inputs.
set -eu

if [ "${1:-}" != "--exact-empty-lan-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-empty-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
CAND=/root/pr333/candidate-5d9f
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = 7913c07f783081c8374d0ae9aa575f799a485111ae351ea0d0c0d24e4a151a2f
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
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
/usr/local/bin/boxweave build-info | grep -q '5d9f837ab858dee1bc3b66bd270f9bd6f7572065'
nft list tables | grep -q 'bw_lan_'
AFTER=$(cat /var/lib/boxweave/scoped/lan-boundary.json)
test "$BEFORE" = "$AFTER"
echo "PR333_A9_SAME_PROTOCOL_UPGRADE=PASS"
