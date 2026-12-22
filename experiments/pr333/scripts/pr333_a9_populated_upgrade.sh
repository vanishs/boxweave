#!/bin/sh
# Populate-lab v1.7.1 -> LAN candidate upgrade. Boxes must already be stopped
# with autostart disabled. Starts Boxes after conversion and checks retained data.
set -eu

if [ "${1:-}" != "--exact-populated-v171-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-populated-v171-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
CAND=/root/pr333/candidate-5d9f
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = 7913c07f783081c8374d0ae9aa575f799a485111ae351ea0d0c0d24e4a151a2f
/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
/usr/local/bin/boxweave build-info | grep -q '05448a92d4e7e9566dc49215b4142c944ef205e5'
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
PROJECT=user-1001
SEED=/root/pr333/a9-seed.json
test -s "$SEED"

echo "INVENTORY_BEFORE"
incus list --project "$PROJECT" --format csv -c nsu
python3 - <<'PY'
import json
from pathlib import Path
seed=json.loads(Path("/root/pr333/a9-seed.json").read_text())
print("SEED_UUIDS", json.dumps(seed["boxes"], sort_keys=True))
PY
nft list tables || true
/usr/local/bin/boxweave build-info

running=$(incus list --project "$PROJECT" --format csv -c ns | awk -F, '$2=="RUNNING"{print}' || true)
if [ -n "$running" ]; then
  echo "boxes still running: $running" >&2
  exit 1
fi

PLAN=$("$CAND/install.sh" --upgrade --plan --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --upgrade --apply --project "$PROJECT" \
  --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
nft list tables
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
nft list tables | grep -q 'bw_lan_'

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
    got=match[0]["config"].get("volatile.uuid") or match[0].get("config",{}).get("volatile.uuid")
    # Incus JSON uses config map
    cfg=match[0].get("config") or {}
    got=cfg.get("volatile.uuid")
    if got!=uuid:
        raise SystemExit(f"UUID mismatch {name}: {got} != {uuid}")
    subprocess.check_call(["incus","start",name,"--project",project])
    data=subprocess.check_output(["incus","exec",name,"--project",project,"--","cat",f"/root/pr333-a9-data-{name}"], text=True)
    if data.strip()!=f"pr333-a9-data-{name}":
        raise SystemExit(f"data mismatch {name}: {data!r}")
    print("RETAINED", name, uuid, data.strip())
print("PR333_A9_POPULATED_UPGRADE=PASS")
PY
