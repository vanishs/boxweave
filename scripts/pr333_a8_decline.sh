#!/bin/sh
# PR #333 A8 decline an uninstall plan without changing the controller.
set -eu

if [ "${1:-}" != "--exact-empty-lan-lab" ]; then
  echo "usage: $0 --exact-empty-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
test -f /root/pr333/src/uninstall.sh
PROJECT=user-1001
BEFORE_SHA=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
BEFORE_INFO=$(/usr/local/bin/boxweave build-info)
BEFORE_LAN=$(sha256sum /var/lib/boxweave/scoped/lan-boundary.json | awk '{print $1}')

echo "INVENTORY_BEFORE"
printf '%s\n' "$BEFORE_INFO"

sh /root/pr333/src/uninstall.sh --scoped --plan --project "$PROJECT" --details >/tmp/pr333-a8-decline-plan.json
python3 - <<'PY'
import json
from pathlib import Path
plan = json.loads(Path("/tmp/pr333-a8-decline-plan.json").read_text())
print("A8_DECLINE_PLAN_READY", plan.get("ready"), flush=True)
if plan.get("ready") is not True:
    raise SystemExit(f"uninstall plan not ready: {plan.get('blockers') or plan.get('ready')}")
PY

echo "DECLINE"
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-guard.service
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$BEFORE_SHA"
test "$(/usr/local/bin/boxweave build-info)" = "$BEFORE_INFO"
test "$(sha256sum /var/lib/boxweave/scoped/lan-boundary.json | awk '{print $1}')" = "$BEFORE_LAN"
nft list tables | grep -q 'bw_lan_'
echo "PR333_A8_DECLINE=PASS"
