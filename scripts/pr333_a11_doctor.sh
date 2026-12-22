#!/bin/sh
# PR #333 A11 read-only Doctor on a healthy installed LAN lab.
# Drift injection is a separate original after this baseline.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
PROJECT=user-1001
RECORD=/var/lib/boxweave/scoped/lan-boundary.json
test -f "$RECORD"

echo "A11_BUILD"
/usr/local/bin/boxweave build-info
echo "A11_STATUS_BEFORE"
systemctl is-active boxweave.service boxweave-scoped-guard.service incus.service
nft list tables
BEFORE=$(sha256sum "$RECORD" /var/lib/boxweave/state/ledger.sqlite | awk '{print $1}')

echo "A11_DOCTOR_SUMMARY"
/usr/local/bin/boxweave doctor --summary -project "$PROJECT" >/tmp/pr333-a11-doctor.json 2>/tmp/pr333-a11-doctor.err
echo "A11_DOCTOR_JSON_BYTES $(wc -c </tmp/pr333-a11-doctor.json)"
# Refuse credential-looking material in Doctor output.
if grep -Eiq 'BEGIN (RSA |OPENSSH )?PRIVATE|token=[A-Za-z0-9_-]{16,}|password=[^[:space:]]+' /tmp/pr333-a11-doctor.json /tmp/pr333-a11-doctor.err; then
  echo "Doctor output contained credential-like material" >&2
  exit 1
fi
python3 - <<'PY'
import json
from pathlib import Path
raw = Path("/tmp/pr333-a11-doctor.json").read_text()
data = json.loads(raw)
print("A11_DOCTOR_KEYS", sorted(data)[:20])
issues = ((data.get("diagnostic") or {}).get("issues")) or data.get("issues") or []
print("A11_ISSUE_COUNT", len(issues) if isinstance(issues, list) else "n/a")
text = raw + Path("/tmp/pr333-a11-doctor.err").read_text()
if "LAN_BOUNDARY_UNVERIFIED" in text:
    raise SystemExit("healthy lab reported LAN_BOUNDARY_UNVERIFIED")
PY

AFTER=$(sha256sum "$RECORD" /var/lib/boxweave/state/ledger.sqlite | awk '{print $1}')
test "$BEFORE" = "$AFTER"
systemctl is-active --quiet boxweave.service
echo "PR333_A11_DOCTOR=PASS"
