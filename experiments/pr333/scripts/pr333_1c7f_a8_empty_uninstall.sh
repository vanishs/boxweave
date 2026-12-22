#!/bin/sh
# PR #333 A8 empty scoped uninstall without reinstall.
# Requires a healthy empty LAN lab and the matching source uninstaller.
set -eu

if [ "${1:-}" != "--exact-empty-lan-lab" ]; then
  echo "usage: $0 --exact-empty-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
test -f /root/pr333/src/uninstall.sh
test -f /root/pr333/src/scripts/uninstall_core.py
PROJECT=user-1001

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
test -e /var/lib/boxweave/scoped/lan-boundary.json
test -z "$(incus list --project "$PROJECT" --format csv -c n)"

echo "UNINSTALL_PLAN"
sh /root/pr333/src/uninstall.sh --scoped --plan --project "$PROJECT" --details >/tmp/pr333-a8-uninstall-plan.json
python3 - <<'PY'
import json
from pathlib import Path
plan = json.loads(Path("/tmp/pr333-a8-uninstall-plan.json").read_text())
print("A8_PLAN_READY", plan.get("ready"), flush=True)
if plan.get("ready") is not True:
    raise SystemExit(f"uninstall plan not ready: {plan.get('blockers') or plan.get('ready')}")
for key in ("host_machine_id_sha256", "review_sha256", "snapshot_sha256"):
    value = plan.get(key) or ""
    if len(value) != 64:
        raise SystemExit(f"missing {key}")
    Path(f"/tmp/pr333-a8-{key}").write_text(value)
PY

echo "UNINSTALL_APPLY"
HOST=$(cat /tmp/pr333-a8-host_machine_id_sha256)
REVIEW=$(cat /tmp/pr333-a8-review_sha256)
SNAPSHOT=$(cat /tmp/pr333-a8-snapshot_sha256)
sh /root/pr333/src/uninstall.sh --scoped --full --project "$PROJECT" --approve-local \
  --confirm-host-sha256 "$HOST" --confirm-review-sha256 "$REVIEW" \
  --expect-snapshot-sha256 "$SNAPSHOT"

echo "INVENTORY_AFTER_UNINSTALL"
if nft list tables 2>/dev/null | grep -q 'bw_lan_'; then
  echo "LAN table remained after uninstall" >&2
  exit 1
fi
if [ -e /usr/local/bin/boxweave ]; then
  echo "controller binary remained after uninstall" >&2
  exit 1
fi
if [ -e /var/lib/boxweave/scoped/lan-boundary.json ]; then
  echo "LAN record remained after uninstall" >&2
  exit 1
fi
echo "PR333_A8_EMPTY_UNINSTALL=PASS"
