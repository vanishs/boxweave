#!/bin/sh
# PR #333 A9: a LAN controller must refuse a candidate that does not declare
# scoped-lan-v1, using the published v1.7.1 binary as the unsupported pair
# unless --downgrade is selected. Requires an empty installed LAN lab.
set -eu

if [ "${1:-}" != "--exact-empty-lan-lab" ]; then
  echo "usage: $0 --exact-empty-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
test -x /root/pr333/candidate-182/install.sh
REL=/root/pr333/v171/boxweave-v1.7.1-linux-amd64
test -x "$REL"
SHA=$(sha256sum "$REL" | awk '{print $1}')
test "$SHA" = 5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
test -z "$(incus list --project user-1001 --format csv -c n)"
BEFORE=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
"$REL" build-info | grep -vq lan_protocol

set +e
OUT=$(/root/pr333/candidate-182/install.sh --upgrade --plan \
  --local-binary "$REL" --sha256 "$SHA" 2>&1)
RC=$?
set -e
echo "A9_MISSING_PROTOCOL_RC=$RC"
printf '%s\n' "$OUT" | tail -n 30
NOW=$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')
test "$NOW" = "$BEFORE"
/usr/local/bin/boxweave build-info | grep -q '"lan_protocol":"scoped-lan-v1"'
test -e /var/lib/boxweave/scoped/lan-boundary.json
if [ "$RC" -eq 0 ]; then
  echo "missing-protocol candidate unexpectedly planned" >&2
  exit 1
fi
echo "PR333_A9_MISSING_PROTOCOL=PASS"
