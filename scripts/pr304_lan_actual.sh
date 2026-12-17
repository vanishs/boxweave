#!/usr/bin/env bash
# Actual P1.1 topology witness, only on a fresh disposable independent Incus.
# Keep the native objects for independent inspection; remove only temporary
# extra-port and unreviewed-route devices that this script created.
set -euo pipefail
[[ $# == 2 && $1 == --fresh-disposable-nested-lab ]]
binary=$(realpath "$2")
[[ -x $binary && $(id -u) == 0 ]]
incus version
# Do not initialize or mutate an existing configured lab/daemon.
python3 - <<'PY'
import json, subprocess
for argv in (["storage", "list"], ["list", "--all-projects"], ["image", "list"]):
    assert json.loads(subprocess.check_output(["incus", *argv, "--format=json"])) == [], argv
projects = json.loads(subprocess.check_output(["incus", "project", "list", "--format=json"]))
assert [p["name"] for p in projects] == ["default"]
networks = json.loads(subprocess.check_output(["incus", "network", "list", "--format=json"]))
assert not any(n["managed"] for n in networks)
PY
incus admin init --preseed <<'EOF'
config: {}
networks: []
storage_pools:
- name: pr304-pool
  driver: dir
profiles:
- name: default
  config: {}
  devices:
    root:
      type: disk
      path: /
      pool: pr304-pool
EOF
incus project create pr304-owner -c features.networks=false -c features.profiles=false -c features.images=false
incus project create pr304-foreign -c features.networks=false -c features.profiles=false -c features.images=false
incus network create pr304-own ipv4.address=10.83.0.1/24 ipv6.address=fd83::1/64 ipv4.nat=true ipv6.nat=true
incus network create pr304-other ipv4.address=198.19.55.1/24 ipv6.address=fd84::1/64 ipv4.nat=true ipv6.nat=true
incus image copy images:alpine/3.22 local: --alias pr304-alpine
create() {
    local project=$1 name=$2 network=$3 ipv4=$4 ipv6=$5
    incus init pr304-alpine "$name" --project "$project" --network "$network"
    incus config device set "$name" eth0 ipv4.address="$ipv4" ipv6.address="$ipv6" --project "$project"
}
create pr304-owner running pr304-own 10.83.0.10 fd83::10
create pr304-owner stopped pr304-own 10.83.0.11 fd83::11
create pr304-foreign foreign pr304-other 198.19.55.10 fd84::10
incus start running --project pr304-owner
incus start foreign --project pr304-foreign
incus list --all-projects
incus network list
ip -j -d link show
ip -j address show
witness() {
    BOXWEAVE_PR304_LAN_WITNESS="$1" "$binary" -test.run '^TestNativeLANActualTopology$' -test.v -test.count=1
}
witness positive
ip link add pr304-extra type dummy
trap 'ip link del pr304-extra' EXIT
ip link set pr304-extra master pr304-own
ip link set pr304-extra up
witness extra-port
ip link del pr304-extra
trap - EXIT
ip link add pr304-route type dummy
trap 'ip link del pr304-route' EXIT
ip link set pr304-route up
ip route add 198.18.44.0/24 dev pr304-route
witness unknown-route
ip link del pr304-route
trap - EXIT
incus network set pr304-other ipv4.routes=198.18.45.0/24
trap 'incus network unset pr304-other ipv4.routes' EXIT
witness native-route
incus network unset pr304-other ipv4.routes
trap - EXIT
witness positive
