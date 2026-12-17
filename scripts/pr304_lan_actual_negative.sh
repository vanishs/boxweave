#!/usr/bin/env bash
# Follow-up on an already verified P1.1 fixture, not a production host.
set -euo pipefail
[[ $# == 3 && $1 == --exact-fixture ]]
binary=$(realpath "$2")
uuid=$3
[[ -x $binary && $(id -u) == 0 ]]
[[ $(incus config get stopped volatile.uuid --project pr304-owner) == "$uuid" ]]
[[ $(incus network get pr304-other ipv4.address) == 198.19.55.1/24 ]]
witness() {
    BOXWEAVE_PR304_LAN_WITNESS="$1" "$binary" -test.run '^TestNativeLANActualTopology$' -test.v -test.count=1
}
witness positive
# Native validation may reject overlapping bridges before they reach the
# candidate. Retain the native refusal, and never treat it as candidate proof.
if incus network set pr304-other ipv4.address=10.83.0.2/24; then
    trap 'incus network set pr304-other ipv4.address=198.19.55.1/24' EXIT
    witness overlap
    incus network set pr304-other ipv4.address=198.19.55.1/24
    trap - EXIT
else
    [[ $(incus network get pr304-other ipv4.address) == 198.19.55.1/24 ]]
    echo 'OVERLAP_NATIVE_REFUSAL: no candidate observation'
fi
# A root-controlled stopped disposable instance only; restore the original
# exact UUID if Incus allows this deliberately invalid test state.
if incus config unset stopped volatile.uuid --project pr304-owner; then
    trap 'incus config set stopped volatile.uuid="$uuid" --project pr304-owner' EXIT
    if [[ -z $(incus config get stopped volatile.uuid --project pr304-owner) ]]; then
        witness identity
    else
        echo 'IDENTITY_NATIVE_RESTORED: no candidate missing-identity observation'
    fi
    incus config set stopped volatile.uuid="$uuid" --project pr304-owner
    trap - EXIT
else
    [[ $(incus config get stopped volatile.uuid --project pr304-owner) == "$uuid" ]]
    echo 'IDENTITY_NATIVE_REFUSAL: no candidate missing-identity observation'
fi
[[ $(incus config get stopped volatile.uuid --project pr304-owner) == "$uuid" ]]
witness positive
