#!/bin/sh
# Resume the held original empty LAN hop using the recorded review.
# Does not pass LAN flags. Does not start a new upgrade.
set -eu

if [ "${1:-}" != "--exact-held-empty-lab" ] || [ "$#" -ne 2 ]; then
  echo "usage: $0 --exact-held-empty-lab REVIEW_SHA" >&2
  exit 2
fi

REVIEW=$2
WRAPPER=/root/pr333/candidate/install.sh
EXPECT=95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65
test "$(id -u)" = 0
test -x "$WRAPPER"
test "${#REVIEW}" -eq 64
test "$(sha256sum /root/pr333/candidate/boxweave | awk '{print $1}')" = "$EXPECT"

echo "STATUS_BEFORE_RESUME"
"$WRAPPER" --upgrade-status
HOST=$("$WRAPPER" --upgrade-status | awk -F= '/^host_machine_id_sha256=/{print $2}')
test "${#HOST}" -eq 64
PHASE=$("$WRAPPER" --upgrade-status | python3 -c 'import json,sys
text=sys.stdin.read()
for line in text.splitlines():
    line=line.strip()
    if line.startswith("{") and "phase" in line:
        print(json.loads(line).get("phase",""))
        break
')
test "$PHASE" = "DRAINING"

"$WRAPPER" --upgrade-resume --project user-1001 \
  --confirm-host-sha256 "$HOST" \
  --upgrade-review-sha256 "$REVIEW"

echo "STATUS_AFTER_RESUME"
"$WRAPPER" --upgrade-status
/usr/local/bin/boxweave build-info
test "$(sha256sum /usr/local/bin/boxweave | awk '{print $1}')" = "$EXPECT"
python3 - <<'PY'
import json
from pathlib import Path
rec = json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
print("LAN_DIGEST", rec.get("Digest"))
print("UPLINKS", rec.get("Boundary", {}).get("Uplinks"))
print("PROTECTED", rec.get("Boundary", {}).get("Protected"))
assert rec.get("Digest") == "7d69377bea0e855685c1f47e04632583a76f71b639b1f1272985a20c42fdde45"
PY
echo "PR333_A9_RESUME_ORIGINAL=PASS review=$REVIEW"
