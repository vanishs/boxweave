#!/usr/bin/env bash
# P4.2 end-to-end on a populated v1.7.1 nested lab: build candidate from an
# exact checkout, reviewed upgrade, LAN migrate, start Boxes, packet proof.
# Usage: pr304_p4_upgrade_acceptance.sh --exact-product-lab /path/to/boxweave/checkout
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 2 ]]
SRC=$(realpath "$2")
[[ $(id -u) == 0 ]]
[[ -d $SRC/.git && -f $SRC/cmd/boxweave/main.go ]]
command -v go >/dev/null
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
PRE=/root/pr304-p4/p42-pre-upgrade.json
[[ -f $PRE ]]
[[ ! -e /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json ]]

WORKDIR=$(mktemp -d /tmp/pr304-p42-upgrade.XXXXXX)
trap 'rm -rf "$WORKDIR"' EXIT
CANDIDATE="$WORKDIR/boxweave"
WRAPPER="$WORKDIR/install.sh"
TESTBIN="$WORKDIR/install.test"
VERSION=1.7.2-dev.pr304p42
SOURCE=$(git -C "$SRC" rev-parse HEAD)

export CGO_ENABLED=1
(
  cd "$SRC"
  go build -trimpath -ldflags "-X main.version=${VERSION} -X main.commit=${SOURCE}" \
    -o "$CANDIDATE" ./cmd/boxweave
  go test -c -o "$TESTBIN" ./internal/install
  python3 scripts/generate_install_wrapper.py --output "$WRAPPER"
)
chmod 0755 "$CANDIDATE" "$WRAPPER" "$TESTBIN"
SHA=$(sha256sum "$CANDIDATE" | awk '{print $1}')
"$CANDIDATE" build-info | tee /root/pr304-p4/p42-candidate-build-info.json
echo "P42_CANDIDATE_SHA256=${SHA}"

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
bash "$SCRIPT_DIR/pr304_p4_upgrade_candidate.sh" --exact-product-lab "$WRAPPER" "$CANDIDATE" "$SHA"

# Migrate requires stopped owned Boxes (no active NIC).
while IFS= read -r name; do
  [[ -n $name ]] || continue
  incus stop "$name" --project "$PROJECT" --force || true
done < <(incus list --project "$PROJECT" --format csv -c n)

bash "$SCRIPT_DIR/pr304_p4_lan_migrate.sh" --exact-product-lab "$TESTBIN"

# Start Boxes again for packet proof.
while IFS= read -r name; do
  [[ -n $name ]] || continue
  incus start "$name" --project "$PROJECT" || true
done < <(incus list --project "$PROJECT" --format csv -c n)
# Wait for Running.
for i in $(seq 1 90); do
  pending=$(incus list --project "$PROJECT" --format csv -c n,s | awk -F, '$2!="RUNNING"{print}' || true)
  [[ -z $pending ]] && break
  sleep 2
done

python3 "$SCRIPT_DIR/pr304_p4_post_migrate_packets.py" "$PRE"
echo P4_2_UPGRADE_ACCEPTANCE_PASS
