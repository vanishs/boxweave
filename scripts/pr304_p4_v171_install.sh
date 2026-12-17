#!/usr/bin/env bash
# P4.2: initialize Incus (if needed), prepare boxweave identity, and install
# exact published v1.7.1 on a nested lab prepared by pr304_nested_lab_prepare.sh.
# Run only as root. No upgrade/migrate here.
set -euo pipefail
[[ ${1:-} == --exact-published-v1.7.1 && $# == 1 ]]
[[ $(id -u) == 0 ]]
command -v incus >/dev/null
systemctl is-active --quiet incus.service
[[ ! -e /var/lib/boxweave/state/ledger.sqlite ]]

# Fresh-plan prerequisites (scoped peer guard / installer).
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends conntrack nftables iptables python3 zstd
command -v conntrack >/dev/null
command -v nft >/dev/null
test -x /usr/sbin/conntrack

# Fresh nested daemon: auto dir pool when uninitialized.
if ! incus storage list --format csv | grep -q .; then
  incus admin init --auto --storage-backend=dir
fi
incus storage list
test -S /var/lib/incus/unix.socket.user

# Layout v2 service identity (MANUAL_INSTALL.md).
if ! getent passwd boxweave >/dev/null; then
  test ! -e /var/lib/boxweave
  test ! -L /var/lib/boxweave
  getent group incus >/dev/null
  mkdir -m 0755 /var/lib/boxweave
  mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade
  useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave
  chmod 0700 /var/lib/boxweave/home
fi
id boxweave
PROJECT="user-$(id -u boxweave)"
# First confined command provisions per-user Project/bridge.
runuser -u boxweave -- incus project list
incus project show "$PROJECT"
incus network show "incusbr-$(id -u boxweave)"

RELEASE=v1.7.1
BASE="https://github.com/vanishs/boxweave/releases/download/${RELEASE}"
WORKDIR=$(mktemp -d /tmp/pr304-p42-v171.XXXXXX)
trap 'rm -rf "$WORKDIR"' EXIT
cd "$WORKDIR"

curl --fail --silent --show-error --location --max-time 180 \
  -o install.sh "${BASE}/install.sh"
curl --fail --silent --show-error --location --max-time 180 \
  -o SHA256SUMS "${BASE}/SHA256SUMS"
# Exact published asset digests from CURRENT_STABLE_RELEASE.md
echo "d307a858687f712b02af3d17f6427d2b5da725f26ccb133e51ae708dbb01f12e  install.sh" | sha256sum -c -
echo "624e7457243647b74124e0266899b5ba9b4e800ded86f3077e8860b0cc33ff48  SHA256SUMS" | sha256sum -c -
sha256sum --ignore-missing -c SHA256SUMS
chmod 0755 install.sh

plan_out=$(mktemp)
./install.sh --plan --version "$RELEASE" --fresh --project "$PROJECT" | tee "$plan_out"
host=$(awk -F= '/^host_machine_id_sha256=/{print $2; exit}' "$plan_out")
review=$(awk -F= '/^scoped_fresh_review_sha256=/{print $2; exit}' "$plan_out")
[[ ${#host} -eq 64 && ${#review} -eq 64 ]]

./install.sh --apply --version "$RELEASE" --fresh --project "$PROJECT" \
  --confirm-host-sha256 "$host" \
  --scoped-fresh-review-sha256 "$review"

systemctl is-active --quiet boxweave.service
BRIDGE="incusbr-$(id -u boxweave)"
/usr/local/bin/boxweave build-info
/usr/local/bin/boxweave install-status -project "$PROJECT"
[[ ! -e /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json ]]
echo "P4_2_V171_INSTALL_PASS project=${PROJECT} bridge=${BRIDGE}"
