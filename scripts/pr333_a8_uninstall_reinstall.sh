#!/bin/sh
# PR #333 A8 empty scoped uninstall and matching candidate reinstall.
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
test -x /root/pr333/candidate/install.sh
test -x /root/pr333/candidate/boxweave
PROJECT=user-1001
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
CAND=/root/pr333/candidate
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
nft list tables
test -e /var/lib/boxweave/scoped/lan-boundary.json
test -z "$(incus list --project "$PROJECT" --format csv -c n)"

echo "UNINSTALL_PLAN"
sh /root/pr333/src/uninstall.sh --scoped --plan --project "$PROJECT" --details >/tmp/pr333-a8-uninstall-plan.json
python3 - <<'PY'
import json
from pathlib import Path
plan = json.loads(Path("/tmp/pr333-a8-uninstall-plan.json").read_text())
print("A8_PLAN_READY", plan.get("ready"), "keys", sorted(plan)[:24], flush=True)
if plan.get("ready") is not True:
    raise SystemExit(f"uninstall plan not ready: {plan.get('blockers') or plan.get('ready')}")
for key in ("host_machine_id_sha256", "review_sha256", "snapshot_sha256"):
    value = plan.get(key) or ""
    if len(value) != 64:
        raise SystemExit(f"missing {key}")
    Path(f"/tmp/pr333-a8-{key}").write_text(value)
PY
# Decline path: plan only, controller remains.
systemctl is-active --quiet boxweave.service
test -x /usr/local/bin/boxweave

echo "UNINSTALL_APPLY"
HOST=$(cat /tmp/pr333-a8-host_machine_id_sha256)
REVIEW=$(cat /tmp/pr333-a8-review_sha256)
SNAPSHOT=$(cat /tmp/pr333-a8-snapshot_sha256)
sh /root/pr333/src/uninstall.sh --scoped --full --project "$PROJECT" --approve-local \
  --confirm-host-sha256 "$HOST" --confirm-review-sha256 "$REVIEW" \
  --expect-snapshot-sha256 "$SNAPSHOT"

echo "INVENTORY_AFTER_UNINSTALL"
nft list tables || true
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

echo "REINSTALL"
PLAN=$("$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^scoped_fresh_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64
"$CAND/install.sh" --apply --fresh --project "$PROJECT" \
  --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --scoped-fresh-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER_REINSTALL"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service boxweave-scoped-guard.service
nft list tables
test -e /var/lib/boxweave/scoped/lan-boundary.json
echo "PR333_A8_UNINSTALL_REINSTALL=PASS"
