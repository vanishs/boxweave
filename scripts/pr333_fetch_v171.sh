#!/bin/sh
# Fetch and verify the published v1.7.1 release assets inside an owned lab.
# Does not install, upgrade or modify host state.
set -eu

if [ "${1:-}" != "--exact-v171" ] || [ "$#" -ne 2 ]; then
  echo "usage: $0 --exact-v171 DESTDIR" >&2
  exit 2
fi

DEST="$2"
test "$(id -u)" = 0
mkdir -p "$DEST"
cd "$DEST"

BASE=https://github.com/vanishs/boxweave/releases/download/v1.7.1
curl -fsSL --retry 3 --max-time 60 "$BASE/SHA256SUMS" -o SHA256SUMS
echo "624e7457243647b74124e0266899b5ba9b4e800ded86f3077e8860b0cc33ff48  SHA256SUMS" | sha256sum -c -
curl -fsSL --retry 3 --max-time 120 "$BASE/boxweave-v1.7.1-linux-amd64" -o boxweave-v1.7.1-linux-amd64
curl -fsSL --retry 3 --max-time 60 "$BASE/install.sh" -o install.sh
curl -fsSL --retry 3 --max-time 60 "$BASE/uninstall.sh" -o uninstall.sh
curl -fsSL --retry 3 --max-time 30 "$BASE/release.json" -o release.json
sha256sum -c --ignore-missing SHA256SUMS
test -f boxweave-v1.7.1-linux-amd64
test -f install.sh
test -f uninstall.sh
test -f release.json
chmod 0755 boxweave-v1.7.1-linux-amd64 install.sh uninstall.sh
./boxweave-v1.7.1-linux-amd64 build-info
python3 - <<'PY'
import json, subprocess
info = json.loads(subprocess.check_output(["./boxweave-v1.7.1-linux-amd64", "build-info"]))
assert info["version"] == "1.7.1"
assert info["commit"] == "05448a92d4e7e9566dc49215b4142c944ef205e5"
assert info["state_schema"] == 10
assert not info.get("lan_protocol")
print("PR333_V171_IDENTITY=PASS")
PY
echo "PR333_FETCH_V171=PASS"
