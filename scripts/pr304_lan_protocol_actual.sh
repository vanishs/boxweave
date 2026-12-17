#!/usr/bin/env bash
# Actual Incus protocol smoke under the marked candidate, dedicated lab only.
# No BoxWeave controller or ACL. This is not a directional Peer grant test.
set -euo pipefail
[[ $# == 2 && $1 == --exact-fixture && $(id -u) == 0 ]]
binary=$(realpath "$2")
[[ -x $binary ]]
[[ $(incus network get pr304-own ipv4.address) == 10.83.0.1/24 ]]
[[ $(incus network get pr304-other ipv4.address) == 198.19.55.1/24 ]]
table=$(python3 -c 'import hashlib; print("bw_lan_"+hashlib.sha256(b"pr304-owner\0pr304-own").hexdigest()[:16])')
if nft list tables | grep -Fx "table inet $table"; then exit 1; fi
python3 - <<'PY'
import json, subprocess
links = json.loads(subprocess.check_output(["ip", "-j", "-d", "link", "show"]))
assert all(x["group"] not in ("31415", "31416") for x in links)
assert {x["ifname"]: x["group"] for x in links if x["ifname"] in ("pr304-own","eth0")} == {"pr304-own":"default","eth0":"default"}
PY
guest() { incus exec running --project pr304-owner -- "$@"; }
# Independent positive controls: DNS via the two native gateways, IPv4/v6
# host echo responds before guard, and the existing DHCP/RA assigned routes.
domain=$(incus network get pr304-own dns.domain)
domain=${domain:-incus}
guest nslookup "running.$domain" 10.83.0.1
guest nslookup "running.$domain" fd83::1
guest ping -c 1 -W 2 10.83.0.1
guest ping6 -c 1 -W 2 fd83::1
guest ip route show
guest ip -6 route show
ip -j -d link show dev pr304-own
for setting in /proc/sys/net/bridge/bridge-nf-call-iptables /proc/sys/net/bridge/bridge-nf-call-ip6tables; do
    if [[ -r "$setting" ]]; then printf '%s=' "$setting"; cat "$setting"; else echo "$setting absent"; fi
done
path=$(mktemp -d)
installed=false
marked_owner=false
marked_uplink=false
started=false
cleanup() {
    if $started; then incus stop stopped --project pr304-owner --force; fi
    if $installed; then nft delete table inet "$table"; fi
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
    BOXWEAVE_PR304_LAN_WITNESS="$1" "$binary" -test.run '^TestNativeLANActualTopology$' -test.v
}
BOXWEAVE_PR304_GUARD_EXPORT="$path/guard.nft" witness guard-export
nft -c -f "$path/guard.nft"
nft -f "$path/guard.nft"
installed=true
witness guard-readback
# Deny ordinary host-local echo, independent of the allowed native services.
rc=0; guest ping -c 1 -W 2 10.83.0.1 || rc=$?; [[ $rc == 1 ]]
rc=0; guest ping6 -c 1 -W 2 fd83::1 || rc=$?; [[ $rc == 1 ]]
# A previously unstarted owner obtains DHCPv4/DHCPv6 and RA under the
# actual installed candidate. Test both endpoints and the direct L2 path.
incus start stopped --project pr304-owner
started=true
for _ in $(seq 1 30); do
    addresses=$(incus exec stopped --project pr304-owner -- ip address show dev eth0)
    if printf '%s\n' "$addresses" | grep -q '10.83.0.11/24' &&
        printf '%s\n' "$addresses" | grep -q 'fd83::11/'; then
        break
    fi
    sleep 1
done
printf '%s\n' "$addresses"
printf '%s\n' "$addresses" | grep -q '10.83.0.11/24'
printf '%s\n' "$addresses" | grep -q 'fd83::11/'
incus exec stopped --project pr304-owner -- ip route show | grep '^default '
incus exec stopped --project pr304-owner -- ip -6 route show | grep '^default '
incus exec stopped --project pr304-owner -- nslookup "running.$domain" 10.83.0.1
incus exec stopped --project pr304-owner -- nslookup "running.$domain" fd83::1
guest ping -c 1 -W 2 10.83.0.11
guest ping6 -c 1 -W 2 fd83::11
echo "ACTUAL_INCUS_DHCP_DNS_RA_ND_DIRECT_L2=PASS"
incus stop stopped --project pr304-owner --force
started=false
witness guard-readback
