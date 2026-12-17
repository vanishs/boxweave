#!/usr/bin/env bash
# P6.2: re-activate topology LAN on an L2 nesting host after uplink drift,
# sealing durable boot plans with an updated candidate, then prove cold boot.
# Usage:
#   pr304_p6_nested_l2_reactivate_seal.sh --exact-l1-host \
#     /path/to/boxweave /path/to/install.test <boxweave-sha256> [l2-host-name]
set -euo pipefail
[[ ${1:-} == --exact-l1-host ]]
[[ $# -eq 4 || $# -eq 5 ]]
CANDIDATE=$(realpath "$2")
ACTIVATE_BIN=$(realpath "$3")
SHA=$4
NAME=${5:-pr304-p62-host}
[[ -f $CANDIDATE && -x $ACTIVATE_BIN && ${#SHA} -eq 64 ]]
[[ $(sha256sum "$CANDIDATE" | awk '{print $1}') == "$SHA" ]]
[[ $(id -u) == 0 ]]
PROJECT="user-$(id -u boxweave)"
systemctl is-active --quiet boxweave.service
incus list "$NAME" --project "$PROJECT" -c n,s >/dev/null
state=$(incus list "$NAME" --project "$PROJECT" --format csv -c s)
[[ $state == RUNNING ]]

# Free busy binary and park Requires drop-in so Incus can start.
incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
systemctl kill -s SIGKILL boxweave-scoped-guard.service boxweave.service 2>/dev/null || true
systemctl stop boxweave.service boxweave-scoped-guard.service 2>/dev/null || true
pkill -9 -x boxweave 2>/dev/null || true
sleep 1
DROP=/etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf
if [[ -f $DROP ]]; then
  mv -f "$DROP" /root/50-boxweave-scoped-guard.conf.p62park
fi
rm -f /etc/systemd/system/incus.service.d/60-p62-boot-recover.conf
systemctl daemon-reload
systemctl reset-failed incus.service boxweave-scoped-guard.service boxweave.service 2>/dev/null || true
systemctl start --job-mode=ignore-dependencies incus.service
for _ in $(seq 1 60); do
  systemctl is-active --quiet incus.service && break
  sleep 1
done
systemctl is-active --quiet incus.service
incus admin waitready --timeout=60
'

incus file push --uid 0 --gid 0 --mode 0755 "$CANDIDATE" \
  "$NAME/usr/local/bin/boxweave.new" --project "$PROJECT"
incus exec "$NAME" --project "$PROJECT" -- mkdir -p /root/pr304-p62/bin /root/pr304-p62/scripts
incus file push --uid 0 --gid 0 --mode 0755 "$ACTIVATE_BIN" \
  "$NAME/root/pr304-p62/bin/install.test" --project "$PROJECT"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
incus file push --uid 0 --gid 0 --mode 0755 "$SCRIPT_DIR/pr304_p3_lan_activate.sh" \
  "$NAME/root/pr304-p62/scripts/pr304_p3_lan_activate.sh" --project "$PROJECT"

incus exec "$NAME" --project "$PROJECT" -- bash -lc "
set -euo pipefail
mv -f /usr/local/bin/boxweave.new /usr/local/bin/boxweave
test \$(sha256sum /usr/local/bin/boxweave | awk '{print \$1}') = '$SHA'
PROJECT=user-\$(id -u boxweave)
BRIDGE=incusbr-\$(id -u boxweave)
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
# Clear prior topology install so activate can rewrite durable plans.
rm -f \"\$JOURNAL\"/installed-policy-v1.json \
  \"\$JOURNAL\"/installed-fence-plan-v1.json \
  \"\$JOURNAL\"/installed-guard-plan-v1.json \
  \"\$JOURNAL\"/installed-workload-v1.json \
  \"\$JOURNAL\"/c0ffee00aabbccddeeff001122334455.json \
  \"\$JOURNAL\"/c0ffee00aabbccddeeff001122334456.json \
  \"\$JOURNAL\"/c0ffee00aabbccddeeff001122334457.json
# Drop any live bw_lan tables.
python3 - <<'PY'
import json, subprocess
try:
    raw = subprocess.check_output(['nft', '-j', 'list', 'tables'], text=True)
except subprocess.CalledProcessError:
    raise SystemExit(0)
data = json.loads(raw)
for entry in data.get('nftables') or []:
    table = entry.get('table') if isinstance(entry, dict) else None
    if not isinstance(table, dict):
        continue
    name = table.get('name') or ''
    if table.get('family') == 'inet' and name.startswith('bw_lan_'):
        subprocess.check_call(['nft', 'delete', 'table', 'inet', name])
        print('deleted', name, flush=True)
PY
# Re-apply exclusive group markers on current links.
python3 - <<PY
import json, subprocess
links = json.loads(subprocess.check_output(['ip', '-j', '-d', 'link', 'show']))
names = {'\$BRIDGE', 'eth0'}
got = {x['ifname']: x for x in links if x['ifname'] in names}
assert set(got) == names, sorted(got)
for name in names:
    subprocess.check_call(['ip', 'link', 'set', 'dev', name, 'group', 'default'])
subprocess.check_call(['ip', 'link', 'set', 'dev', '\$BRIDGE', 'group', '31415'])
subprocess.check_call(['ip', 'link', 'set', 'dev', 'eth0', 'group', '31416'])
print('P62_GROUPS_APPLIED', flush=True)
PY
systemctl start boxweave.service || true
for _ in \$(seq 1 60); do
  systemctl is-active --quiet boxweave.service && break
  sleep 1
done
systemctl is-active --quiet boxweave.service
# New original avoids journal replay of the pre-drift activation.
export BOXWEAVE_PR304_LAN_ACTIVATE=1
export BOXWEAVE_PR304_LAN_PROJECT=\"\$PROJECT\"
export BOXWEAVE_PR304_LAN_BRIDGE=\"\$BRIDGE\"
export BOXWEAVE_PR304_LAN_UPLINK=eth0
export BOXWEAVE_PR304_LAN_ORIGINAL=c0ffee00aabbccddeeff001122334457
/root/pr304-p62/bin/install.test -test.run '^TestPR304P23NativeActivateBoot\$' -test.v -test.count=1
test -f \"\$JOURNAL\"/installed-policy-v1.json
test -f \"\$JOURNAL\"/installed-fence-plan-v1.json
test -f \"\$JOURNAL\"/installed-guard-plan-v1.json
test -f \"\$JOURNAL\"/installed-workload-v1.json
python3 -c \"import json; p=json.load(open('\$JOURNAL/installed-policy-v1.json')); assert p.get('bridge_group'); print('bridge_group', p['bridge_group'])\"
echo P6_2_L2_REACTIVATE_SEAL_PASS
# Restore Requires drop-in for real cold-boot proof.
if [[ -f /root/50-boxweave-scoped-guard.conf.p62park ]]; then
  mv -f /root/50-boxweave-scoped-guard.conf.p62park /etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf
fi
systemctl daemon-reload
"

echo P6_2_L2_PLAN_SEAL_PASS

# Cold-boot the L2 nesting host with Requires restored.
incus stop "$NAME" --project "$PROJECT"
incus start "$NAME" --project "$PROJECT"
for _ in $(seq 1 90); do
  if incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-guard.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet incus.service 2>/dev/null \
    && incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave.service 2>/dev/null; then
    break
  fi
  sleep 2
done
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave-scoped-guard.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet incus.service
incus exec "$NAME" --project "$PROJECT" -- systemctl is-active --quiet boxweave.service
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-fence-plan-v1.json
incus exec "$NAME" --project "$PROJECT" -- test -f \
  /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-guard-plan-v1.json
echo P6_2_L2_COLD_BOOT_CONTROLLER_PASS
