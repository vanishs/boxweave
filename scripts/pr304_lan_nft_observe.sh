#!/usr/bin/env bash
# Inspect candidate nft JSON in the exact disposable PR304 nested lab.
set -euo pipefail
[[ $# == 2 && $1 == --exact-fixture ]]
binary=$(realpath "$2")
[[ -x $binary && $(id -u) == 0 ]]
table=$(python3 -c 'import hashlib; print("bw_lan_"+hashlib.sha256(b"pr304-owner\0pr304-own").hexdigest()[:16])')
[[ $(incus network get pr304-own ipv4.address) == 10.83.0.1/24 ]]
[[ $(incus network get pr304-other ipv4.address) == 198.19.55.1/24 ]]
# Do not replace an existing table or use a broad flush.
nft list tables | grep -Fx "table inet $table" && exit 1
path=$(mktemp -d)
trap 'rm -rf "$path"' EXIT
BOXWEAVE_PR304_LAN_WITNESS=guard-export BOXWEAVE_PR304_GUARD_EXPORT="$path/guard.nft" "$binary" -test.run '^TestNativeLANActualTopology$' -test.v
nft -c -f "$path/guard.nft"
nft -f "$path/guard.nft"
trap 'nft delete table inet "$table"; rm -rf "$path"' EXIT
nft -j -a -n list table inet "$table"
nft -d netlink -j -a list table inet "$table"
nft delete table inet "$table"
trap 'rm -rf "$path"' EXIT
! nft list tables | grep -Fx "table inet $table"
