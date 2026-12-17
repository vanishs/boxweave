#!/usr/bin/env bash
# P6.1: fresh-install a reviewed local BoxWeave candidate inside the nesting host.
# Prerequisites: Zabbly Incus ready (inner_host_setup), root, no prior BoxWeave.
# Args: --exact-nesting-host /path/to/install.sh /path/to/boxweave <sha256>
set -euo pipefail
[[ ${1:-} == --exact-nesting-host && $# == 4 ]]
WRAPPER=$(realpath "$2")
CANDIDATE=$(realpath "$3")
SHA=$4
[[ -x $WRAPPER && -f $CANDIDATE && ${#SHA} -eq 64 ]]
[[ $(id -u) == 0 ]]
[[ $(sha256sum "$CANDIDATE" | awk '{print $1}') == "$SHA" ]]
command -v incus >/dev/null
for _ in $(seq 1 60); do
  if systemctl is-active --quiet incus.service; then
    break
  fi
  sleep 1
done
systemctl is-active --quiet incus.service
incus admin waitready --timeout=60
[[ ! -e /var/lib/boxweave/state/ledger.sqlite ]]

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends conntrack nftables iptables python3 zstd
command -v conntrack >/dev/null
command -v nft >/dev/null
test -x /usr/sbin/conntrack

# Nested daemon AppArmor off is required before bridge/dnsmasq creation.
systemctl show incus.service -p Environment --value | grep -q 'INCUS_SECURITY_APPARMOR=false'

if ! incus storage list --format csv | grep -q .; then
  incus admin init --auto --storage-backend=dir
elif ! incus network list --format csv | awk -F, '$1=="incusbr0"{found=1} END{exit !found}'; then
  # Resume after a prior admin-init that created storage but failed on
  # AppArmor-gated bridge creation.
  incus network create incusbr0 \
    ipv4.address=auto ipv4.nat=true \
    ipv6.address=auto ipv6.nat=true
fi
incus storage list
incus network show incusbr0 >/dev/null
test -S /var/lib/incus/unix.socket.user

if ! getent passwd boxweave >/dev/null; then
  test ! -e /var/lib/boxweave
  test ! -L /var/lib/boxweave
  getent group incus >/dev/null
  mkdir -m 0755 /var/lib/boxweave
  mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade
  useradd --create-home --home-dir /var/lib/boxweave/home --gid incus \
    --shell /usr/sbin/nologin boxweave
  chmod 0700 /var/lib/boxweave/home
fi
id boxweave
PROJECT="user-$(id -u boxweave)"
runuser -u boxweave -- incus project list
incus project show "$PROJECT"
incus network show "incusbr-$(id -u boxweave)"
# Allow exact lxc.apparmor.profile=unchanged for workload Boxes under the
# inherited enforcing ancestor (see NESTING / BH-019 nested Incus notes).
incus project set "$PROJECT" restricted.containers.lowlevel=allow
incus project show "$PROJECT" | grep -q 'restricted.containers.lowlevel: allow'

plan_out=$(mktemp)
trap 'rm -f "$plan_out"' EXIT
"$WRAPPER" --plan --fresh --local-binary "$CANDIDATE" --sha256 "$SHA" \
  --project "$PROJECT" | tee "$plan_out"
host=$(awk -F= '/^host_machine_id_sha256=/{print $2; exit}' "$plan_out")
review=$(awk -F= '/^scoped_fresh_review_sha256=/{print $2; exit}' "$plan_out")
[[ ${#host} -eq 64 && ${#review} -eq 64 ]]

"$WRAPPER" --apply --fresh --local-binary "$CANDIDATE" --sha256 "$SHA" \
  --project "$PROJECT" \
  --confirm-host-sha256 "$host" \
  --scoped-fresh-review-sha256 "$review"

systemctl is-active --quiet boxweave.service
BRIDGE="incusbr-$(id -u boxweave)"
/usr/local/bin/boxweave build-info
/usr/local/bin/boxweave install-status -project "$PROJECT"
[[ ! -e /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json ]]
echo "P6_1_INNER_FRESH_INSTALL_PASS project=${PROJECT} bridge=${BRIDGE}"
