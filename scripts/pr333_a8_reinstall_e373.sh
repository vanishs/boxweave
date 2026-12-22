#!/bin/sh
# PR #333 A8 reinstall after completed empty scoped uninstall.
# Uses the reviewed HEAD candidate-e373 bytes, not the older candidate path.
set -eu

if [ "${1:-}" != "--exact-uninstalled-lab" ]; then
  echo "usage: $0 --exact-uninstalled-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
PROJECT=user-1001
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
CAND=/root/pr333/candidate-e373
EXPECT=d015f27169c15eef401f66d7f107254815d7444802168a07c181e93c6853c649

echo "A8R_BEFORE"
if [ -e /usr/local/bin/boxweave ]; then
  echo "controller still installed" >&2
  exit 1
fi
if [ -e /var/lib/boxweave/scoped/lan-boundary.json ]; then
  echo "LAN record still present" >&2
  exit 1
fi
if nft list tables 2>/dev/null | grep -q 'bw_lan_'; then
  echo "LAN table still present" >&2
  exit 1
fi
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
echo "A8R_CANDIDATE_SHA $SHA"
test "$SHA" = "$EXPECT"
"$CAND/boxweave" build-info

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

echo "A8R_AFTER"
/usr/local/bin/boxweave build-info
INST=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
echo "A8R_INSTALLED_SHA $INST"
test "$INST" = "$EXPECT"
systemctl is-active --quiet boxweave.service
systemctl is-active --quiet boxweave-scoped-guard.service
test -e /var/lib/boxweave/scoped/lan-boundary.json
nft list tables | grep -q 'bw_lan_'
/usr/local/bin/boxweave build-info | grep -q '"commit":"e373e5bae5b3bcefd1b097fd4f8e61855453de5f"'
echo "PR333_A8_REINSTALL_E373=PASS"
