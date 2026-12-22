#!/bin/sh
# Reviewed fresh install for the A10 S2.5 lab after native-bootstrap and simwan start.
# Uplink is the disposable s25s6host fixture. Protected outer prefixes stay protected.
set -eu

if [ "${1:-}" != "--exact-s25-lab" ]; then
  echo "usage: $0 --exact-s25-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
CAND=/root/pr333/candidate-9eeb2f08
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "fd9a220df6d2b781dc1a094bf117d0603da9f845b9626335bcd7bd0a3d911031"
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=s25s6host
PROJECT=user-1001
ip link show "$UPLINK" >/dev/null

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
print("LAN_DIGEST", rec.get("Digest"))
print("UPLINKS", rec.get("Boundary", {}).get("Uplinks"))
print("PROTECTED", rec.get("Boundary", {}).get("Protected"))
assert rec.get("Boundary", {}).get("Protected") == ["10.249.1.0/24", "fd42:13bd:c9f1:24a3::/64"]
assert rec.get("Boundary", {}).get("Uplinks", [{}])[0].get("Name") == "s25s6host"
PY
echo PR333_A10_S25_INSTALL=PASS
