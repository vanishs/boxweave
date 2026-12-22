#!/bin/sh
# PR #333 A11 Doctor on a drifted LAN record. Read-only: restore exact bytes.
set -eu

if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
RECORD=/var/lib/boxweave/scoped/lan-boundary.json
test -f "$RECORD"
BACKUP=/tmp/pr333-a11-lan-boundary.json.bak
cp -a "$RECORD" "$BACKUP"
restore() {
  cp -a "$BACKUP" "$RECORD"
}
trap restore EXIT

python3 - <<'PY'
import json
from pathlib import Path
p = Path("/var/lib/boxweave/scoped/lan-boundary.json")
d = json.loads(p.read_text())
d["Digest"] = "0" * 64
p.write_text(json.dumps(d, indent=2) + "\n")
PY

set +e
/usr/local/bin/boxweave doctor --summary -project user-1001 >/tmp/pr333-a11-drift.json 2>/tmp/pr333-a11-drift.err
rc=$?
set -e
echo "A11_DRIFT_RC $rc"
cat /tmp/pr333-a11-drift.err | tail -n 20
python3 - <<'PY'
from pathlib import Path
text = Path("/tmp/pr333-a11-drift.json").read_text() + Path("/tmp/pr333-a11-drift.err").read_text()
print("A11_DRIFT_HAS_UNVERIFIED", "LAN_BOUNDARY_UNVERIFIED" in text or "UNVERIFIED" in text)
if "LAN_BOUNDARY" not in text and "UNVERIFIED" not in text and "drift" not in text.lower():
    raise SystemExit("drifted Doctor did not report a LAN or unverified finding")
PY
# Doctor must not rewrite the drifted record back to the original digest.
python3 - <<'PY'
import json
from pathlib import Path
d = json.loads(Path("/var/lib/boxweave/scoped/lan-boundary.json").read_text())
if d.get("Digest") != "0" * 64:
    raise SystemExit("Doctor mutated the drifted LAN record")
print("A11_DRIFT_NO_REPAIR=PASS")
PY
restore
trap - EXIT
cmp -s "$BACKUP" "$RECORD"
echo "PR333_A11_DOCTOR_DRIFT=PASS"
