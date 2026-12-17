#!/usr/bin/env bash
# P1.2 exact lab: install only the candidate table and an unrelated test
# bridge table. No active BoxWeave runtime or production table mutation.
set -euo pipefail
[[ $# == 2 && $1 == --exact-fixture ]]
binary=$(realpath "$2")
[[ -x $binary && $(id -u) == 0 ]]
[[ $(incus network get pr304-own ipv4.address) == 10.83.0.1/24 ]]
[[ $(incus network get pr304-other ipv4.address) == 198.19.55.1/24 ]]
table=$(python3 -c 'import hashlib; print("bw_lan_"+hashlib.sha256(b"pr304-owner\0pr304-own").hexdigest()[:16])')
bridge=bw_pg_3040000000000000
tables=$(nft list tables)
if printf '%s\n' "$tables" | grep -Fx "table inet $table" ||
    printf '%s\n' "$tables" | grep -Fx "table bridge $bridge"; then
    exit 1
fi
path=$(mktemp -d)
created_inet=false
created_bridge=false
marked_owner=false
marked_uplink=false
# Only the dedicated lab's exact reviewed owner bridge and relative uplink.
python3 - <<'PY'
import json, subprocess
links = json.loads(subprocess.check_output(["ip", "-j", "-d", "link", "show"]))
assert all(x["group"] not in ("31415", "31416") for x in links)
assert {x["ifname"]:x["group"] for x in links if x["ifname"] in ("pr304-own","eth0")} == {"pr304-own":"default","eth0":"default"}
PY
cleanup() {
    if $created_inet; then nft delete table inet "$table"; fi
    if $created_bridge; then nft delete table bridge "$bridge"; fi
    if $marked_owner; then ip link set dev pr304-own group 0; fi
    if $marked_uplink; then ip link set dev eth0 group 0; fi
    rm -rf "$path"
}
trap cleanup EXIT
ip link set dev pr304-own group 31415
marked_owner=true
ip link set dev eth0 group 31416
marked_uplink=true
witness() {
    BOXWEAVE_PR304_LAN_WITNESS="$1" "$binary" -test.run '^TestNativeLANActualTopology$' -test.v -test.count=1
}
BOXWEAVE_PR304_GUARD_EXPORT="$path/guard.nft" witness guard-export
nft -c -f "$path/guard.nft"
nft add table bridge "$bridge"
created_bridge=true
nft "add chain bridge $bridge protect { type filter hook forward priority -250; policy accept; }"
nft -j -a list table bridge "$bridge" > "$path/bridge.before"
nft -f "$path/guard.nft"
created_inet=true
witness guard-readback
nft add rule inet "$table" route_forward counter accept
witness guard-tamper
reset_candidate() {
    nft delete table inet "$table"
    created_inet=false
    nft -f "$path/guard.nft"
    created_inet=true
    witness guard-readback
}
reset_candidate
handle=$(nft -j -a list table inet "$table" | python3 -c 'import json,sys; print(next(x["rule"]["handle"] for x in json.load(sys.stdin)["nftables"] if "rule" in x and x["rule"]["chain"]=="route_forward"))')
nft replace rule inet "$table" route_forward handle "$handle" counter accept
witness guard-tamper
reset_candidate
handle=$(nft -j -a list table inet "$table" | python3 -c 'import json,sys; print(next(x["rule"]["handle"] for x in json.load(sys.stdin)["nftables"] if "rule" in x and x["rule"]["chain"]=="route_forward"))')
nft delete rule inet "$table" route_forward handle "$handle"
witness guard-tamper
reset_candidate
nft -j -a list table bridge "$bridge" > "$path/bridge.after"
cmp "$path/bridge.before" "$path/bridge.after"
echo 'unrelated bridge table unchanged'
