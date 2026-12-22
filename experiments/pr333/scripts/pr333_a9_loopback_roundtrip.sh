#!/bin/sh
# PR #333 A9 retained loopback Forward downgrade and immediate re-upgrade.
# Boxes must already be stopped with autostart false. Does not start Boxes.
set -eu

if [ "${1:-}" != "--exact-populated-lan-lab" ] || [ "$#" -ne 4 ]; then
  echo "usage: $0 --exact-populated-lan-lab CANDDIR CAND_SHA CAND_COMMIT" >&2
  exit 2
fi

CAND=$2
CSHA=$3
COMMIT=$4
REL=/root/pr333/v171
WORK=/root/pr333/a9-ledger
PROJECT=user-1001
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
test -x "$REL/boxweave-v1.7.1-linux-amd64"
test "$(sha256sum "$CAND/boxweave" | awk '{print $1}')" = "$CSHA"
SHA=$(sha256sum "$REL/boxweave-v1.7.1-linux-amd64" | awk '{print $1}')
test "$SHA" = 5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
/usr/local/bin/boxweave build-info | grep -q "$COMMIT"
test -f "$WORK/before.json"
test -f "$WORK/stopped.json"
test -f /root/pr333/a9-loopback.json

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

PLAN=$("$CAND/install.sh" --downgrade --plan --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64
"$CAND/install.sh" --downgrade --apply --project "$PROJECT" --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA" --confirm-host-sha256 "$HOST" --upgrade-review-sha256 "$REVIEW"

/usr/local/bin/boxweave build-info | grep -q '"version":"1.7.1"'
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$SHA"
test ! -e /var/lib/boxweave/scoped/lan-boundary.json
if nft list tables | grep -q 'bw_lan_'; then
  echo "LAN table remained after downgrade" >&2
  exit 1
fi
python3 /root/pr333/lan_ledger_check.py capture "$PROJECT" > "$WORK/legacy.json"
chmod 0600 "$WORK/legacy.json"
python3 - <<'PY'
import json, subprocess
inv = json.load(open("/root/pr333/a9-loopback.json"))
listen = subprocess.check_output(
    ["incus", "--project", "user-1001", "config", "device", "get", inv["name"], inv["device"], "listen"],
    text=True,
).strip()
connect = subprocess.check_output(
    ["incus", "--project", "user-1001", "config", "device", "get", inv["name"], inv["device"], "connect"],
    text=True,
).strip()
if listen != inv["proxy"]["listen_local"] or connect != inv["proxy"]["connect_local"]:
    raise SystemExit(f"legacy native proxy changed: {listen} {connect}")
print("A9_LEGACY_NATIVE", listen, connect, flush=True)
PY

PLAN=$("$CAND/install.sh" --upgrade --plan --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$CSHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^upgrade_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64
"$CAND/install.sh" --upgrade --apply --project "$PROJECT" \
  --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$CSHA" \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
/usr/local/bin/boxweave build-info | grep -q "$COMMIT"
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$CSHA"
nft list tables | grep -q 'bw_lan_'
python3 /root/pr333/lan_ledger_check.py capture "$PROJECT" > "$WORK/restored.json"
chmod 0600 "$WORK/restored.json"
python3 - <<'PY'
import json, subprocess
inv = json.load(open("/root/pr333/a9-loopback.json"))
listen = subprocess.check_output(
    ["incus", "--project", "user-1001", "config", "device", "get", inv["name"], inv["device"], "listen"],
    text=True,
).strip()
connect = subprocess.check_output(
    ["incus", "--project", "user-1001", "config", "device", "get", inv["name"], inv["device"], "connect"],
    text=True,
).strip()
if listen != inv["proxy"]["listen_local"] or connect != inv["proxy"]["connect_local"]:
    raise SystemExit(f"restored native proxy changed: {listen} {connect}")
print("A9_RESTORED_NATIVE", listen, connect, flush=True)
PY
python3 /root/pr333/lan_ledger_check.py compare --require forward \
  "$WORK/before.json" "$WORK/stopped.json" "$WORK/legacy.json" "$WORK/restored.json"
echo "PR333_A9_LOOPBACK_ROUNDTRIP=PASS"
