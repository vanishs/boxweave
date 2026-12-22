#!/bin/sh
# Fresh install of the pinned bb2f0294 candidate on the surviving A7 parent.
# Uplink is the disposable ordinary-LAN fixture. Outer prefixes stay protected.
set -eu

if [ "${1:-}" != "--exact-surviving-parent" ]; then
  echo "usage: $0 --exact-surviving-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
CAND=/root/pr333/candidate
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
test "$(sha256sum "$CAND/install.sh" | awk '{print $1}')" = "b64780bf54155a0d702e47c55b81f00f247c06074854bfa1d879ecba5c878a80"
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=s25s6host
PROJECT=user-1001
ip link show "$UPLINK" >/dev/null
ip -4 route get 192.168.254.2 | grep -q 'dev s25s6host'

echo "INVENTORY_BEFORE"
ip -br addr
ip route
"$CAND/boxweave" build-info
echo "CANDIDATE_SHA=$SHA"

PLAN=$("$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^scoped_fresh_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --apply --fresh --project "$PROJECT" --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --scoped-fresh-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
sha256sum /usr/local/bin/boxweave
systemctl is-active boxweave.service boxweave-network.service || true
echo "PR333_A7_PARENT_INSTALL=PASS sha=$SHA review=$REVIEW"
