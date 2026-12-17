#!/usr/bin/env bash
# P1.3 feasibility probe: no existing interface or table is modified.
set -euo pipefail
[[ $# == 1 && $1 == --dedicated-lab && $(id -u) == 0 ]]
router="bwgrp-r-$$"
peer="bwgrp-p-$$"
ip netns add "$router"
trap 'ip netns del "$router"' EXIT
ip netns add "$peer"
trap 'ip netns del "$peer"; ip netns del "$router"' EXIT
ip -n "$router" link set lo up
ip -n "$peer" link set lo up
pair() {
    ip -n "$router" link add name witness0 index 42 type veth peer name eth0 netns "$peer"
    ip -n "$router" addr add 198.18.77.1/24 dev witness0
    ip -n "$router" addr add fd77::1/64 dev witness0
    ip -n "$peer" addr add 198.18.77.2/24 dev eth0
    ip -n "$peer" addr add fd77::2/64 dev eth0
    ip -n "$router" link set witness0 up
    ip -n "$peer" link set eth0 up
    sleep 2
}
probe() {
    local want=$1 family=$2 dest=$3 rc=0
    ip netns exec "$peer" ping "$family" -c 1 -W 2 "$dest" || rc=$?
    [[ $rc == "$want" ]]
    echo "GROUP_PROBE family=$family expected_rc=$want observed_rc=$rc"
}
both() { probe "$1" -4 198.18.77.1; probe "$1" -6 fd77::1; }
pair
both 0
ip -n "$router" link set dev witness0 group 31415
ip -n "$router" -j -d link show dev witness0
ip netns exec "$router" nft -f - <<'EOF'
table inet bw_group_witness {
 chain input {
  type filter hook input priority -150; policy accept;
  meta iif 42 meta iifname "witness0" meta iifgroup 31415 icmp type echo-request accept
  meta iif 42 meta iifname "witness0" meta iifgroup 31415 icmpv6 type echo-request accept
  icmp type echo-request counter drop
  icmpv6 type echo-request counter drop
 }
 chain output {
  type filter hook output priority -150; policy accept;
  meta oif 42 meta oifname "witness0" meta oifgroup 31415 icmp type echo-reply accept
  meta oif 42 meta oifname "witness0" meta oifgroup 31415 icmpv6 type echo-reply accept
  icmp type echo-reply counter drop
  icmpv6 type echo-reply counter drop
 }
}
EOF
both 0
ip netns exec "$router" nft -d netlink -j -a list table inet bw_group_witness
ip -n "$router" link set dev witness0 group 0
both 1
ip -n "$router" link set dev witness0 group 31415
both 0
ip -n "$router" link del witness0
pair
ip -n "$router" -j -d link show dev witness0
both 1
ip netns exec "$router" nft -j -a list table inet bw_group_witness
ip netns exec "$router" nft delete table inet bw_group_witness
both 0
echo "GROUP_SAME_NAME_INDEX_REPLACEMENT=PASS"
