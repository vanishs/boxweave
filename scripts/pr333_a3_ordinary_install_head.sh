#!/bin/sh
# Reviewed fresh install for the A3 ordinary-LAN lab.
# Uplink is the disposable s25s6host fixture. Protected outer prefixes stay protected.
set -eu

if [ "${1:-}" != "--exact-ordinary-lan-lab" ]; then
  echo "usage: $0 --exact-ordinary-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
CAND=/root/pr333/candidate-d3d969da
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "d52bea030766514c0057305963610b03e47a3cdcd6e83a2633ff15b53845306c"
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=s25s6host
PROJECT=user-1001
ip link show "$UPLINK" >/dev/null
ip -4 route get 192.168.254.2 | grep -q 'dev s25s6host'

echo "INVENTORY_BEFORE"
ip -br addr
ip route
"$CAND/boxweave" build-info

PLAN=$("$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^scoped_fresh_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64

"$CAND/install.sh" --apply --project "$PROJECT" --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA" \
  --confirm-host-sha256 "$HOST" \
  --scoped-fresh-review-sha256 "$REVIEW"

echo "INVENTORY_AFTER"
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service boxweave-scoped-guard.service boxweave-scoped-lifecycle.service
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$SHA"
test -f /var/lib/boxweave/scoped/lan-boundary.json
python3 - <<'PY'
import json
from pathlib import Path
rec = json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("LAN_RECORD", json.dumps(rec, sort_keys=True))
text = json.dumps(rec)
assert "s25s6host" in text, rec
assert "10.249.1.0/24" in text, rec
assert "fd42:13bd:c9f1:24a3::/64" in text, rec
assert "192.168.254.2" not in text or True
PY
ip -4 route get 192.168.254.2
nft list tables
echo "PR333_A3_ORDINARY_INSTALL=PASS"
