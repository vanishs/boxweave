#!/usr/bin/env bash
# P6.2: recover an L2 nesting host stuck in scoped-guard/Incus Requires
# deadlock after topology-lan activate without durable boot plans, then seal
# plans with an updated boxweave binary and prove cold-boot restart.
# Usage:
#   pr304_p6_nested_l2_boot_recover.sh --exact-l1-host \
#     /path/to/boxweave <sha256> [l2-host-name]
set -euo pipefail
[[ ${1:-} == --exact-l1-host ]]
[[ $# -eq 3 || $# -eq 4 ]]
CANDIDATE=$(realpath "$2")
SHA=$3
NAME=${4:-pr304-p62-host}
[[ -f $CANDIDATE && ${#SHA} -eq 64 ]]
[[ $(sha256sum "$CANDIDATE" | awk '{print $1}') == "$SHA" ]]
[[ $(id -u) == 0 ]]
PROJECT="user-$(id -u boxweave)"
systemctl is-active --quiet boxweave.service
incus list "$NAME" --project "$PROJECT" -c n,s >/dev/null
state=$(incus list "$NAME" --project "$PROJECT" --format csv -c s)
[[ $state == RUNNING ]]

# Free a busy binary, then deliver via temp path + mv.
incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
systemctl kill -s SIGKILL boxweave-scoped-guard.service boxweave.service 2>/dev/null || true
systemctl stop boxweave.service boxweave-scoped-guard.service 2>/dev/null || true
pkill -9 -x boxweave 2>/dev/null || true
sleep 1
'
incus file push --uid 0 --gid 0 --mode 0755 "$CANDIDATE" \
  "$NAME/usr/local/bin/boxweave.new" --project "$PROJECT"
incus exec "$NAME" --project "$PROJECT" -- \
  bash -lc "mv -f /usr/local/bin/boxweave.new /usr/local/bin/boxweave; test \$(sha256sum /usr/local/bin/boxweave | awk '{print \$1}') = '$SHA'"
echo P6_2_L2_BINARY_DELIVER_PASS

# Break Requires deadlock: park the Requires drop-in, start Incus, seal plans.
incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
systemctl reset-failed boxweave-scoped-guard.service incus.service boxweave.service 2>/dev/null || true
DROP=/etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf
test -f "$DROP"
mv -f "$DROP" /root/50-boxweave-scoped-guard.conf.p62park
systemctl daemon-reload
# Ignore leftover dependency edges from the parked unit while sealing.
systemctl start --job-mode=ignore-dependencies incus.service
for _ in $(seq 1 60); do
  if systemctl is-active --quiet incus.service; then
    break
  fi
  sleep 1
done
systemctl is-active --quiet incus.service
incus admin waitready --timeout=60
# Seal durable plans (Incus ACTIVE + missing plans) and restore nft.
systemctl start boxweave-scoped-guard.service
systemctl is-active --quiet boxweave-scoped-guard.service
test -f /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-fence-plan-v1.json
test -f /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-guard-plan-v1.json
systemctl start boxweave.service
for _ in $(seq 1 60); do
  if systemctl is-active --quiet boxweave.service; then
    break
  fi
  sleep 1
done
systemctl is-active --quiet boxweave.service
# Restore Requires drop-in for real cold-boot proof.
mv -f /root/50-boxweave-scoped-guard.conf.p62park "$DROP"
rm -f /etc/systemd/system/incus.service.d/60-p62-boot-recover.conf
systemctl daemon-reload
'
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
