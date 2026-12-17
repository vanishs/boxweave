#!/usr/bin/env bash
# P6.1: inner Incus+BoxWeave install + layer-relative isolation acceptance.
# Requires: nesting host Box already created (p61-host.json), root on the
# parent topology lab. Installs an independent controller inside the host
# Box, activates topology-lan-v1 there, and proves layer-local LAN/Peer
# positives with no inherited parent token/socket.
# Usage: pr304_p6_nested_l01_accept.sh --exact-product-lab
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 1 ]]
[[ $(id -u) == 0 ]]
PROJECT="user-$(id -u boxweave)"
HOST_JSON=${BOXWEAVE_PR304_P61_OUT:-/root/pr304-p4/p61-host.json}
test -f "$HOST_JSON"
NAME=$(python3 -c "import json; print(json.load(open('$HOST_JSON'))['name'])")
BOX_ID=$(python3 -c "import json; print(json.load(open('$HOST_JSON'))['box_id'])")
echo "P61_HOST=$NAME id=$BOX_ID"

# Nesting must be enabled on the host Box.
nest=$(incus config get "$NAME" security.nesting --project "$PROJECT" || true)
[[ $nest == true ]]
echo P6_1_HOST_NESTING_TRUE_PASS

# Parent private socket must not be visible inside the nesting host.
if incus exec "$NAME" --project "$PROJECT" -- test -S /var/lib/incus/unix.socket 2>/dev/null; then
  echo "parent Incus socket leaked into nesting host" >&2
  exit 1
fi
# Parent BoxWeave state directory is not a guest path by default; confirm
# no accidental bind of the parent controller state.
if incus exec "$NAME" --project "$PROJECT" -- test -d /var/lib/boxweave/state 2>/dev/null; then
  echo "parent boxweave state present inside nesting host before install" >&2
  exit 1
fi
echo P6_1_NO_PARENT_SOCKET_LEAK_PASS

# Inner Incus install (Zabbly/Ubuntu path used by nested lab prepare).
incus exec "$NAME" --project "$PROJECT" -- bash -lc '
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
if ! command -v incus >/dev/null; then
  apt-get update -qq
  apt-get install -y -qq curl gnupg ca-certificates
  # Prefer already-present nested prepare helper if delivered later.
  apt-get install -y -qq incus || true
fi
command -v incus
incus version || true
'
echo P6_1_INNER_INCUS_PROBE_PASS

# Further install/activate/Peer steps continue in follow-up commits once
# the nesting host exists and Incus package baseline is confirmed.
echo P6_1_NESTED_L01_PARTIAL
echo "next: full inner controller install + topology activate + Peer matrix"
