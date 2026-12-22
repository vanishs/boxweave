#!/bin/sh
# Start the disposable A3 ordinary-LAN namespace on a bootstrapped nested lab.
# Does not install BoxWeave, change protected prefixes, or reuse an existing namespace.
set -eu

if [ "${1:-}" != "--exact-bootstrapped-lab" ]; then
  echo "usage: $0 --exact-bootstrapped-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test -S /var/lib/incus/unix.socket
test -S /var/lib/incus/unix.socket.user
systemctl is-active --quiet incus.service
test ! -e /usr/local/bin/boxweave
test ! -e /var/lib/boxweave/scoped/lan-boundary.json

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
print("PR333_A3_ORDINARY_LAN_REVIEW=PASS")
PY

umask 077
work=/root/pr333/a3-ordinary-lan
test ! -e "$work"
mkdir -m 0700 "$work"
export BW_S25_SIMWAN_LAB=1
python3 /root/pr333/s25_simwan6.py start --bridge "$net" --workdir "$work" --ordinary-lan
echo "LAN_IP=192.168.254.2"
ip -4 route get 192.168.254.2
ip -4 addr show dev s25s6host
ip netns exec s25simwan6 ip -4 addr show
PIN=$(openssl x509 -in "$work/simwan6.crt" -outform DER | sha256sum | awk '{print $1}')
echo "PR333_A3_CERT_PIN=$PIN"
nohup ip netns exec s25simwan6 python3 /root/pr333/lan_installed_https.py serve 192.168.254.2 \
  --cert "$work/simwan6.crt" --key "$work/simwan6.key" \
  >/root/pr333/a3-https.log 2>&1 &
echo $! > /root/pr333/a3-https.pid
sleep 1
python3 /root/pr333/lan_installed_https.py allow 192.168.254.2 --pin "$PIN"
echo "PR333_A3_ORDINARY_LAN_START=PASS work=$work pin=$PIN"
