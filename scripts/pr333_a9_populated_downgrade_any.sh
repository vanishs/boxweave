#!/bin/sh
# Populate-lab LAN candidate -> published v1.7.1 downgrade.
# Usage: $0 --exact-populated-lan-lab CANDDIR
# Stops Boxes, disables autostart, downgrades, then starts Boxes and checks retained data.
set -eu

if [ "$#" -ne 2 ] || [ "$1" != "--exact-populated-lan-lab" ]; then
  echo "usage: $0 --exact-populated-lan-lab CANDDIR" >&2
  exit 2
fi

CAND=$2
test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
REL=/root/pr333/v171
test -x "$CAND/install.sh"
test -x "$REL/boxweave-v1.7.1-linux-amd64"
SHA=$(sha256sum "$REL/boxweave-v1.7.1-linux-amd64" | awk '{print $1}')
test "$SHA" = 5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
PROJECT=user-1001
SEED=/root/pr333/a9-seed.json
test -s "$SEED"

echo "STOP_BEFORE_DOWNGRADE"
incus list --project "$PROJECT" --format csv -c n | while IFS= read -r name; do
  test -n "$name" || continue
  incus config set "$name" --project "$PROJECT" boot.autostart false
  state=$(incus info "$name" --project "$PROJECT" | awk '/^Status:/{print $2}')
  if [ "$state" = "RUNNING" ]; then
    incus stop "$name" --project "$PROJECT"
  fi
done
running=$(incus list --project "$PROJECT" --format csv -c ns | awk -F, '$2=="RUNNING"{print}' || true)
if [ -n "$running" ]; then
  echo "boxes still running: $running" >&2
  exit 1
fi

echo "INVENTORY_BEFORE"
nft list tables || true
/usr/local/bin/boxweave build-info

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

python3 - <<'PY'
import json, subprocess
from pathlib import Path
seed=json.loads(Path("/root/pr333/a9-seed.json").read_text())
project="user-1001"
for name, uuid in seed["boxes"].items():
    out=subprocess.check_output(["incus","list",name,"--project",project,"--format","json"], text=True)
    rows=json.loads(out)
    match=[r for r in rows if r.get("name")==name]
    if len(match)!=1:
        raise SystemExit(f"missing instance {name}")
    cfg=match[0].get("config") or {}
    got=cfg.get("volatile.uuid")
    if got!=uuid:
        raise SystemExit(f"UUID mismatch {name}: {got} != {uuid}")
    subprocess.check_call(["incus","start",name,"--project",project])
    data=subprocess.check_output(["incus","exec",name,"--project",project,"--","cat",f"/root/pr333-a9-data-{name}"], text=True)
    if data.strip()!=f"pr333-a9-data-{name}":
        raise SystemExit(f"data mismatch {name}: {data!r}")
    print("RETAINED", name, uuid, data.strip())
print("PR333_A9_POPULATED_DOWNGRADE=PASS")
PY
