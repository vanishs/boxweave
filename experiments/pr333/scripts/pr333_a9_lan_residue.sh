#!/bin/sh
# Installed LAN publication residue refusals on an owned nested lab.
# Leaves the planted residue in place. Does not erase a suspect file.
# Usage:
#   $0 --exact-installed-lab before-activation
#   $0 --exact-installed-lab downgrade
set -eu

if [ "$#" -ne 2 ] || [ "$1" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab before-activation|downgrade" >&2
  exit 2
fi
MODE=$2
case "$MODE" in
  before-activation|downgrade) ;;
  *) echo "unsupported mode: $MODE" >&2; exit 2 ;;
esac

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
SCOPED=/var/lib/boxweave/scoped
TMP=$SCOPED/.lan-boundary.json.tmp
FINAL=$SCOPED/lan-boundary.json
test -d "$SCOPED"
test -e "$FINAL"
test ! -e "$TMP"

echo "INVENTORY_BEFORE"
/usr/local/bin/boxweave build-info
sha256sum /usr/local/bin/boxweave
cat "$FINAL"
echo

# Plant a root-owned 0600 residue that is not an approved conversion prefix.
umask 077
printf 'foreign-lan-residue\n' > "$TMP"
chmod 0600 "$TMP"
BEFORE=$(sha256sum "$TMP" | awk '{print $1}')
echo "PLANTED_TMP=$BEFORE"
ls -l "$TMP"

set +e
if [ "$MODE" = before-activation ]; then
  CAND=/root/pr333/candidate
  test -x "$CAND/install.sh"
  test -x "$CAND/boxweave"
  SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
  OUT=$("$CAND/install.sh" --upgrade --plan --local-binary "$CAND/boxweave" --sha256 "$SHA" 2>&1)
  RC=$?
else
  CAND=/root/pr333/candidate
  REL=/root/pr333/v171
  test -x "$CAND/install.sh"
  test -x "$REL/boxweave-v1.7.1-linux-amd64"
  SHA=$(sha256sum "$REL/boxweave-v1.7.1-linux-amd64" | awk '{print $1}')
  OUT=$("$CAND/install.sh" --downgrade --plan --local-binary "$REL/boxweave-v1.7.1-linux-amd64" --sha256 "$SHA" 2>&1)
  RC=$?
fi
set -e
printf '%s\n' "$OUT"
echo "PLAN_RC=$RC"

test -e "$TMP"
AFTER=$(sha256sum "$TMP" | awk '{print $1}')
test "$AFTER" = "$BEFORE"
echo "RESIDUE_UNCHANGED=$AFTER"
test -e "$FINAL"
/usr/local/bin/boxweave build-info

if [ "$RC" -eq 0 ]; then
  echo "PR333_A9_LAN_RESIDUE=FAIL mode=$MODE plan succeeded"
  exit 1
fi
echo "$OUT" | grep -q 'UPGRADE_EXTERNAL_STATE_UNVERIFIED' || {
  echo "PR333_A9_LAN_RESIDUE=FAIL mode=$MODE missing UPGRADE_EXTERNAL_STATE_UNVERIFIED"
  exit 1
}
echo "PR333_A9_LAN_RESIDUE=PASS mode=$MODE"
