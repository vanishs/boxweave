#!/bin/sh
# Reviewed fresh install for the d1f5cb76 A3 public-exit lab after native bootstrap.
# Uplink is the lab eth0 public route. Protected outer prefixes stay protected.
set -eu

if [ "${1:-}" != "--exact-public-lab" ]; then
  echo "usage: $0 --exact-public-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
CAND=/root/pr333/candidate
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=eth0
PROJECT=user-1001
ip link show "$UPLINK" >/dev/null
ip -4 route get 1.1.1.1 | grep -q "dev $UPLINK"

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
assert rec.get("Boundary", {}).get("Uplinks", [{}])[0].get("Name") == "eth0"
PY
echo PR333_A3_PUBLIC_INSTALL=PASS
