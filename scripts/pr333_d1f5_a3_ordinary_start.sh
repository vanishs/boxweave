#!/bin/sh
# Start the disposable ordinary-LAN fixture on the d1f5cb76 A3 lab.
# Runs after nested Incus bootstrap and before reviewed wrapper planning.
# Does not install BoxWeave, import images, or change Host forwarding.
set -eu

if [ "${1:-}" != "--exact-ordinary-lan-lab" ]; then
  echo "usage: $0 --exact-ordinary-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
test "$(sha256sum /root/pr333/s25_simwan6.py | awk '{print $1}')" = \
  "f112f62f6ced6a0dc57cdb198d740816538f13a1a44dc78f0dbfecff7fb79956"
test "$(stat -c %a /root/pr333/s25_simwan6.py)" = 755
net="incusbr-$(id -u boxweave)"
test "$net" = "incusbr-1001"
work=/root/pr333/a3-ordinary-lan
test ! -e "$work"

python3 - <<'PY'
import ipaddress, json, subprocess
LAN = ipaddress.ip_network("192.168.254.0/30")
protected = [
    ipaddress.ip_network("10.249.1.0/24"),
    ipaddress.ip_network("fd42:13bd:c9f1:24a3::/64"),
]
bridge4 = subprocess.check_output(
    ["incus", "network", "get", "incusbr-1001", "ipv4.address"], text=True
).strip()
guest4 = ipaddress.ip_interface(bridge4).network
print("GUEST4", guest4)
print("BRIDGE4", bridge4)
assert not LAN.overlaps(guest4), (LAN, guest4)
for prefix in protected:
    assert not LAN.overlaps(prefix), (LAN, prefix)
routes = json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "table", "all"], text=True))
for row in routes:
    dst = row.get("dst", "default")
    print("ROUTE", dst, row.get("dev"))
    if dst not in ("default", "0.0.0.0/0"):
        net = ipaddress.ip_network(dst, strict=False)
        assert not LAN.overlaps(net), (LAN, net)
print("A3_ORDINARY_OVERLAP_REVIEW=PASS")
PY

umask 077
mkdir -m 0700 "$work"
BW_S25_SIMWAN_LAB=1 python3 /root/pr333/s25_simwan6.py start --bridge "$net" --workdir "$work" --ordinary-lan
ip -br addr show s25s6host
ip -n s25simwan6 -br addr show s25s6edge
ip -4 route get 192.168.254.2
ping -c 1 -W 2 192.168.254.2
openssl x509 -in "$work/simwan6.crt" -noout -fingerprint -sha256
echo "PR333_A3_ORDINARY_LAN_START=PASS work=$work"
