#!/bin/sh
# Ka: reviewed forward upgrade from installed v1.7.1 to local pr304ka candidate.
# Differs from pr304_p4_upgrade_candidate.sh only in accepted candidate version
# identity (1.7.2-dev.pr304ka). No LAN activate/migrate.
# Usage: pr304_ka_upgrade_candidate.sh --exact-product-lab \
#   /path/to/install.sh /path/to/boxweave <sha256>
set -eu
[ "$#" -eq 4 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
WRAPPER=$(realpath "$2")
CANDIDATE=$(realpath "$3")
SHA=$4
[ -x "$WRAPPER" ] && [ -f "$CANDIDATE" ] && [ "${#SHA}" -eq 64 ]
[ "$(id -u)" -eq 0 ]
[ "$(sha256sum "$CANDIDATE" | awk '{print $1}')" = "$SHA" ]
command -v boxweave >/dev/null
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"

info=$("$CANDIDATE" build-info)
echo "$info"
echo "$info" | grep -q '"version":"1.7.2-dev.pr304ka"'
echo "$info" | grep -q '"forward_baseline":"scoped-evolution-v1"'
echo "$info" | grep -q '"state_schema":10'

plan_out=$(mktemp)
cleanup() { rm -f "$plan_out"; }
trap cleanup EXIT
"$WRAPPER" --upgrade --plan --local-binary "$CANDIDATE" --sha256 "$SHA" \
	--project "$PROJECT" | tee "$plan_out"
host=$(awk -F= '/^host_machine_id_sha256=/{print $2; exit}' "$plan_out")
review=$(awk -F= '/^upgrade_review_sha256=/{print $2; exit}' "$plan_out")
[ "${#host}" -eq 64 ] && [ "${#review}" -eq 64 ]

"$WRAPPER" --upgrade --apply --local-binary "$CANDIDATE" --sha256 "$SHA" \
	--project "$PROJECT" \
	--confirm-host-sha256 "$host" \
	--upgrade-review-sha256 "$review"

systemctl is-active --quiet boxweave.service
/usr/local/bin/boxweave build-info
/usr/local/bin/boxweave build-info | grep -q '1.7.2-dev.pr304ka'
[ ! -e /var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json ]
echo "KA_UPGRADE_CANDIDATE_PASS project=${PROJECT}"
