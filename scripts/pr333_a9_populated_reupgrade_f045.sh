#!/bin/sh
# Populated published v1.7.1 -> f04549ad LAN candidate re-upgrade.
# Boxes must already be stopped with autostart false. Uses the newer wrapper.
# Leaves Boxes stopped so a later MCP start can be observed separately.
set -eu

if [ "${1:-}" != "--exact-populated-v171-lab" ]; then
  echo "usage: $0 --exact-populated-v171-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
CAND=/root/pr333/candidate-f045
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = 352e1484ecf49990d6eb566329079c489b12346c133206bc30be832371ae5749
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
/usr/local/bin/boxweave build-info | grep -q '05448a92d4e7e9566dc49215b4142c944ef205e5'
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
PROJECT=user-1001

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
incus list --project "$PROJECT" --format csv -c n,s,config:volatile.uuid
nft list tables || true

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

echo "UPGRADE_PLAN"
PLAN=$("$CAND/install.sh" --upgrade --plan --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

echo "UPGRADE_APPLY"
"$CAND/install.sh" --upgrade --apply --project "$PROJECT" \
  --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
sha256sum /usr/local/bin/boxweave
systemctl is-active boxweave.service
incus list --project "$PROJECT" --format csv -c n,s,config:volatile.uuid
nft list tables
python3 - <<'PY'
import json
from pathlib import Path
d=json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("Digest", d.get("Digest"))
prot=d.get("Boundary", d).get("Protected") if isinstance(d.get("Boundary", d), dict) else None
print("Protected", prot or d.get("Protected"))
PY
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
/usr/local/bin/boxweave build-info | grep -q 'f04549ad87ab9a6065ba3416348243401d397195'
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = 352e1484ecf49990d6eb566329079c489b12346c133206bc30be832371ae5749
nft list tables | grep -q 'bw_lan_'
echo "PR333_A9_POPULATED_REUPGRADE=PASS"
