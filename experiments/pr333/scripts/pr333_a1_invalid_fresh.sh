#!/bin/sh
# PR #333 A1 invalid fresh-install refusals on an empty nested lab.
# Does not apply a successful install. Leaves persistent BoxWeave state unchanged
# if every case refuses as required.
set -eu

if [ "${1:-}" != "--exact-empty-lab" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-empty-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
test ! -e /etc/systemd/system/boxweave.service
CAND=/root/pr333/candidate
OLD=/root/pr333/v171
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
test -x "$OLD/boxweave-v1.7.1-linux-amd64"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
OLDSHA=$(sha256sum "$OLD/boxweave-v1.7.1-linux-amd64" | awk '{print $1}')
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
fail=0

refuse() {
  name=$1
  shift
  set +e
  out=$("$@" 2>&1)
  rc=$?
  set -e
  echo "CASE=$name rc=$rc"
  echo "$out" | tail -n 20
  if [ "$rc" -eq 0 ]; then
    echo "FAIL $name unexpectedly succeeded"
    fail=1
  else
    echo "PASS $name refused"
  fi
  if [ -e /usr/local/bin/boxweave ] || [ -e /etc/systemd/system/boxweave.service ] || [ -e /var/lib/boxweave/state ]; then
    echo "FAIL $name wrote persistent install state"
    fail=1
  fi
}

echo "BEFORE_TABLES"
nft list tables || true

refuse old-candidate \
  "$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$OLD/boxweave-v1.7.1-linux-amd64" --sha256 "$OLDSHA"

refuse stale-binary-digest \
  "$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 0000000000000000000000000000000000000000000000000000000000000000

refuse invalid-protected \
  "$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected 'not-a-prefix' \
  --local-binary "$CAND/boxweave" --sha256 "$SHA"

OWNED=$(incus network get incusbr-1001 ipv4.address)
OWNED_NET=$(python3 -c "import ipaddress,sys; print(ipaddress.IPv4Interface(sys.argv[1]).network)" "$OWNED")
refuse overlapping-owned-protected \
  "$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$OWNED_NET" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA"

refuse missing-uplink \
  "$CAND/install.sh" --plan --fresh --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA"

# Stale review digest must refuse apply before writes.
PLAN=$("$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
refuse stale-review-apply \
  "$CAND/install.sh" --apply --fresh --project user-1001 --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --scoped-fresh-review-sha256 1111111111111111111111111111111111111111111111111111111111111111

# Conflicting IPv4/IPv6 default exits: add a second IPv4 default on dummy0, then restore.
ip link add dummy0 type dummy
ip link set dummy0 up
ip addr add 192.0.2.1/24 dev dummy0
ip route add default via 192.0.2.2 dev dummy0 metric 50
refuse conflicting-defaults \
  "$CAND/install.sh" --plan --fresh --lan-uplink @default --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA"
ip route del default via 192.0.2.2 dev dummy0 metric 50 || true
ip addr del 192.0.2.1/24 dev dummy0 || true
ip link del dummy0 || true

# Changed exit after review: plan with eth0, then apply naming a different existing link.
PLAN=$("$CAND/install.sh" --plan --fresh --lan-uplink eth0 --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^scoped_fresh_review_sha256=/{print $2}')
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
refuse changed-exit-after-review \
  "$CAND/install.sh" --apply --fresh --project user-1001 --lan-uplink incusbr0 --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --scoped-fresh-review-sha256 "$REVIEW"

echo "AFTER_TABLES"
nft list tables || true
test ! -e /usr/local/bin/boxweave
if [ "$fail" -ne 0 ]; then
  echo "PR333_A1_INVALID_FRESH=FAIL"
  exit 1
fi
echo "PR333_A1_INVALID_FRESH=PASS"
