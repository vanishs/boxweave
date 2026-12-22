#!/bin/sh
# Install published v1.7.1 on an empty nested lab using its matching installer.
set -eu

if [ "${1:-}" != "--exact-empty-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-empty-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
REL=/root/pr333/v171
test -x "$REL/install.sh"
test -x "$REL/boxweave-v1.7.1-linux-amd64"
SHA=$(sha256sum "$REL/boxweave-v1.7.1-linux-amd64" | awk '{print $1}')
test "$SHA" = 5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f
PROJECT=user-1001

echo "INVENTORY_BEFORE"
ip -br addr
nft list tables || true
"$REL/boxweave-v1.7.1-linux-amd64" build-info

PLAN=$("$REL/install.sh" --plan --fresh --scoped-peer-fresh \
  --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^scoped_fresh_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$REL/install.sh" --apply --fresh --scoped-peer-fresh --project "$PROJECT" \
  --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --scoped-fresh-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables || true
echo "PR333_V171_FRESH_APPLY=PASS"
