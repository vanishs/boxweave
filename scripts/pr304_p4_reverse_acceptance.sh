#!/usr/bin/env bash
# P4.3: reverse topology→legacy, prove legacy LAN deny, re-migrate forward,
# prove topology LAN allow again. Lab must already be on the candidate with
# topology-lan-v1 and a P4.2 pre-upgrade inventory JSON.
# Usage: pr304_p4_reverse_acceptance.sh --exact-product-lab /path/to/checkout
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 2 ]]
SRC=$(realpath "$2")
[[ $(id -u) == 0 ]]
[[ -d $SRC/.git && -f $SRC/cmd/boxweave/main.go ]]
command -v go >/dev/null
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
PRE=/root/pr304-p4/p42-pre-upgrade.json
JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json
[[ -f $PRE ]]
[[ -e $JOURNAL ]]

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
WORKDIR=$(mktemp -d /tmp/pr304-p43-reverse.XXXXXX)
trap 'rm -rf "$WORKDIR"' EXIT
TESTBIN="$WORKDIR/install.test"
export CGO_ENABLED=1
( cd "$SRC" && go test -c -o "$TESTBIN" ./internal/install )
chmod 0755 "$TESTBIN"

stop_all() {
  while IFS= read -r name; do
    [[ -n $name ]] || continue
    incus stop "$name" --project "$PROJECT" --force || true
  done < <(incus list --project "$PROJECT" --format csv -c n)
}

start_all() {
  while IFS= read -r name; do
    [[ -n $name ]] || continue
    incus start "$name" --project "$PROJECT" || true
  done < <(incus list --project "$PROJECT" --format csv -c n)
  for _ in $(seq 1 90); do
    pending=$(incus list --project "$PROJECT" --format csv -c n,s | awk -F, '$2!="RUNNING"{print}' || true)
    [[ -z $pending ]] && break
    sleep 2
  done
}

stop_all
bash "$SCRIPT_DIR/pr304_p4_lan_reverse.sh" --exact-product-lab "$TESTBIN"
[[ ! -e $JOURNAL ]]
start_all
python3 "$SCRIPT_DIR/pr304_p4_post_reverse_packets.py" "$PRE"

# Re-migrate forward. Forward script requires default groups then sets exclusive
# markers; reverse leaves the reviewed exclusive groups in place.
stop_all
BRIDGE="incusbr-$(id -u boxweave)"
UPLINK=eth0
ip link set dev "$BRIDGE" group default
ip link set dev "$UPLINK" group default
# New journal original: reverse retains the prior fence original receipt.
export BOXWEAVE_PR304_LAN_ORIGINAL=a9b8c7d6e5f4039281706b5a4c3d2e1f
bash "$SCRIPT_DIR/pr304_p4_lan_migrate.sh" --exact-product-lab "$TESTBIN"
[[ -e $JOURNAL ]]
start_all
python3 "$SCRIPT_DIR/pr304_p4_post_migrate_packets.py" "$PRE"
echo P4_3_REVERSE_REUPGRADE_PASS
