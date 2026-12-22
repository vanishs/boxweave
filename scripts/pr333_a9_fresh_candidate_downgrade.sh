#!/bin/sh
# Fresh LAN candidate -> published v1.7.1 downgrade using the newer wrapper.
# Requires an empty scoped-lan-v1 lab and verified v1.7.1 assets.
set -eu

if [ "${1:-}" != "--exact-empty-lan-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-empty-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
CAND=/root/pr333/candidate-5d9f
REL=/root/pr333/v171
test -x "$CAND/install.sh"
test -x "$REL/boxweave-v1.7.1-linux-amd64"
SHA=$(sha256sum "$REL/boxweave-v1.7.1-linux-amd64" | awk '{print $1}')
test "$SHA" = 5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
test -z "$(incus list --project user-1001 --format csv -c n)"
PROJECT=user-1001

echo "INVENTORY_BEFORE"
nft list tables || true
ip -d link show eth0 || true
/usr/local/bin/boxweave build-info
test -e /var/lib/boxweave/scoped/lan-boundary.json

PLAN=$("$CAND/install.sh" --downgrade --plan \
  --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --downgrade --apply --project "$PROJECT" \
  --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
if nft list tables | grep -q 'bw_lan_'; then
  echo "LAN table remained after downgrade" >&2
  exit 1
fi
if [ -e /var/lib/boxweave/scoped/lan-boundary.json ]; then
  echo "lan-boundary.json remained after downgrade" >&2
  exit 1
fi
echo "PR333_A9_FRESH_CANDIDATE_DOWNGRADE=PASS"
