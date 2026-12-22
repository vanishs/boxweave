#!/bin/sh
# Start the ordinary-LAN namespace on the surviving A7 parent after nested bootstrap.
# Does not install BoxWeave, does not reboot, and does not weaken protected prefixes.
set -eu

if [ "${1:-}" != "--exact-surviving-parent" ]; then
  echo "usage: $0 --exact-surviving-parent" >&2
  exit 2
fi

test "$(id -u)" = 0
test -S /var/lib/incus/unix.socket
test ! -e /usr/local/bin/boxweave
test ! -e /var/lib/boxweave/scoped/lan-boundary.json
test "$(sha256sum /root/pr333/s25_simwan6.py | awk '{print $1}')" = "f112f62f6ced6a0dc57cdb198d740816538f13a1a44dc78f0dbfecff7fb79956"

uid=$(id -u boxweave)
net="incusbr-$uid"
incus network show "$net" >/dev/null
GUEST4=$(incus network get "$net" ipv4.address)

python3 - "$GUEST4" <<'PY'
import ipaddress, json, subprocess, sys
lan = ipaddress.ip_network("192.168.254.0/30")
protected = [
    ipaddress.ip_network("10.249.1.0/24"),
    ipaddress.ip_network("fd42:13bd:c9f1:24a3::/64"),
]
guest = ipaddress.ip_interface(sys.argv[1]).network
print("GUEST4", guest)
print("LAN", lan)
for p in protected:
    if lan.overlaps(p):
        raise SystemExit("ordinary LAN overlaps protected prefix")
if lan.overlaps(guest):
    raise SystemExit("ordinary LAN overlaps guest bridge")
routes = json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "table", "all"], text=True))
for row in routes:
    dst = row.get("dst", "default")
    if dst not in ("default", "0.0.0.0/0"):
        if lan.overlaps(ipaddress.ip_network(dst, strict=False)):
            raise SystemExit("ordinary LAN route collision: " + dst)
print("PR333_A7_PARENT_LAN_REVIEW=PASS")
PY

umask 077
work=/root/pr333/a7-ordinary-lan
test ! -e "$work"
mkdir -m 0700 "$work"
export BW_S25_SIMWAN_LAB=1
python3 /root/pr333/s25_simwan6.py start --bridge "$net" --workdir "$work" --ordinary-lan
echo "LAN_IP=192.168.254.2"
ip -4 route get 192.168.254.2
ip -4 addr show dev s25s6host
ip netns exec s25simwan6 ip -4 addr show
echo "PR333_A7_PARENT_LAN_START=PASS work=$work"
