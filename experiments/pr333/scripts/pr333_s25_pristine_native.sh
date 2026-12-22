#!/bin/sh
# PR #333 A10 pristine nested native-plan / native-bootstrap path.
# Runs only as guest root on a clean nesting lab. Does not install BoxWeave,
# weaken AppArmor, mount a parent Incus socket, or bootstrap over partial state.
set -eu

if [ "$#" -lt 2 ] || [ "$1" != "--exact-pristine-lab" ]; then
  echo "usage: $0 --exact-pristine-lab CANDIDATE [PLAN|BOOTSTRAP DIGEST]" >&2
  exit 2
fi
CANDIDATE=$2
ACTION=${3:-PLAN}
DIGEST=${4:-}

test "$(id -u)" = 0
test -x "$CANDIDATE"
. /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 24.04
test "$(ps -p 1 -o comm=)" = systemd
hostnamectl set-hostname bw-s25-mcp-l1
test "$(hostname)" = bw-s25-mcp-l1
test ! -e /var/lib/boxweave
test ! -e /usr/local/bin/boxweave
test ! -e /var/lib/incus
! id boxweave >/dev/null 2>&1
awk '$5 ~ /^\/(var\/lib|run)\/incus(\/|$)/ {bad=1} END {exit bad}' /proc/self/mountinfo
echo S25_PRISTINE_CLEAN_STATE=PASS

export DEBIAN_FRONTEND=noninteractive
apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update -qq
apt-get install -y --no-install-recommends ca-certificates curl gpg python3 >/dev/null
install -d -m 0755 /etc/apt/keyrings
curl -fsSL --retry 2 --max-time 40 https://pkgs.zabbly.com/key.asc -o /tmp/s25-zabbly.asc
python3 - <<'PY'
import subprocess
text = subprocess.check_output(["gpg", "--show-keys", "--with-colons", "/tmp/s25-zabbly.asc"], text=True)
want = "4EFC590696CB15B87C73A3AD82CC8797C838DCFD"
for line in text.splitlines():
    fields = line.split(":")
    if fields[0] == "fpr":
        if len(fields) > 9 and fields[9] == want:
            raise SystemExit(0)
        break
raise SystemExit("unexpected Incus signing key")
PY
install -m 0644 /tmp/s25-zabbly.asc /etc/apt/keyrings/s25-zabbly.asc
cat > /etc/apt/sources.list.d/s25-zabbly.sources <<'EOF'
Enabled: yes
Types: deb
URIs: https://pkgs.zabbly.com/incus/stable
Suites: noble
Components: main
Architectures: amd64
Signed-By: /etc/apt/keyrings/s25-zabbly.asc
EOF
apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update -qq
pkg="$(apt-cache madison incus | awk -F'|' '$1 ~ /^[[:space:]]*incus[[:space:]]*$/ {gsub(/^[[:space:]]+|[[:space:]]+$/, "", $2); print $2; exit}')"
echo "S25_PRISTINE_INCUS_APT=$pkg"
test -n "$pkg"

install -d -m 0700 /root/pr333
"$CANDIDATE" native-plan -incus-package-version "$pkg" | tee /root/pr333/s25-native-plan.json
python3 - <<'PY'
import json
from pathlib import Path
report = json.loads(Path("/root/pr333/s25-native-plan.json").read_text())
assert report["mode"] == "fresh-install-proposed", report
print("S25_PRISTINE_NATIVE_PLAN=PASS", report["plan_sha256"])
PY

if [ "$ACTION" = PLAN ]; then
  echo S25_PRISTINE_NATIVE_PLAN_ONLY=PASS
  exit 0
fi
if [ "$ACTION" != BOOTSTRAP ]; then
  echo "unknown action $ACTION" >&2
  exit 2
fi
review="$(python3 -c 'import json; print(json.load(open("/root/pr333/s25-native-plan.json"))["plan_sha256"])')"
test "$DIGEST" = "$review"
"$CANDIDATE" native-bootstrap -incus-package-version "$pkg" -native-plan-sha256 "$review" -approve-native-bootstrap | tee /root/pr333/s25-native-apply.json
python3 - <<'PY'
import json
from pathlib import Path
report = json.loads(Path("/root/pr333/s25-native-apply.json").read_text())
assert report["mode"] == "new-daemon-ready", report
print("S25_PRISTINE_NATIVE_BOOTSTRAP=PASS")
PY
test -S /var/lib/incus/unix.socket
test -S /var/lib/incus/unix.socket.user
systemctl is-active --quiet incus.service
echo S25_PRISTINE_LOCAL_DAEMON=PASS
