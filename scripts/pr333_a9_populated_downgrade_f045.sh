#!/bin/sh
# Populated f04549ad candidate -> published v1.7.1 downgrade.
# Boxes must already be stopped with autostart false. Uses the newer wrapper.
set -eu

if [ "${1:-}" != "--exact-populated-lan-lab" ]; then
  echo "usage: $0 --exact-populated-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
CAND=/root/pr333/candidate-f045
REL=/root/pr333/v171
test -x "$CAND/install.sh"
test -x "$REL/boxweave-v1.7.1-linux-amd64"
SHA=$(sha256sum "$REL/boxweave-v1.7.1-linux-amd64" | awk '{print $1}')
test "$SHA" = 5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f
CSHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$CSHA" = 352e1484ecf49990d6eb566329079c489b12346c133206bc30be832371ae5749
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
PROJECT=user-1001

running=$(incus list --project "$PROJECT" --format csv -c ns | awk -F, '$2=="RUNNING"{print}' || true)
if [ -n "$running" ]; then
  echo "boxes still running: $running" >&2
  exit 1
fi
autostart=$(incus list --project "$PROJECT" --format csv -c n,config:boot.autostart | awk -F, '$2=="true"{print}' || true)
if [ -n "$autostart" ]; then
  echo "autostart still enabled: $autostart" >&2
  exit 1
fi

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
incus list --project "$PROJECT" --format csv -c n,s,config:volatile.uuid
nft list tables
python3 - <<'PY'
import json
from pathlib import Path
d=json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("Digest", d.get("Digest"))
PY

echo "DOWNGRADE_PLAN"
PLAN=$("$CAND/install.sh" --downgrade --plan --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

echo "DOWNGRADE_APPLY"
"$CAND/install.sh" --downgrade --apply --project "$PROJECT" --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA" --confirm-host-sha256 "$HOST" --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
sha256sum /usr/local/bin/boxweave
incus list --project "$PROJECT" --format csv -c n,s,config:volatile.uuid
nft list tables
test ! -e /var/lib/boxweave/scoped/lan-boundary.json
if nft list tables | grep -q 'bw_lan_'; then
  echo "LAN table remained after downgrade" >&2
  exit 1
fi
echo "PR333_A9_POPULATED_DOWNGRADE=PASS"
