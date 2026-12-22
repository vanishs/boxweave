#!/bin/sh
# Start the ordinary-LAN HTTPS responder inside the disposable s25simwan6 namespace.
set -eu

if [ "${1:-}" != "--exact-ordinary-lan-lab" ]; then
  echo "usage: $0 --exact-ordinary-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test "$(sha256sum /root/pr333/lan_installed_https.py | awk '{print $1}')" = \
  "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
work=/root/pr333/a3-ordinary-lan
test -f "$work/simwan6.crt"
test -f "$work/simwan6.key"
test -f "$work/simwan6.json"
ip netns exec s25simwan6 true
if ip netns exec s25simwan6 ss -ltn | grep -q '192.168.254.2:8443'; then
  echo "PR333_A3_ORDINARY_SERVE=ALREADY"
  openssl x509 -in "$work/simwan6.crt" -outform DER | sha256sum
  exit 0
fi
umask 077
nohup ip netns exec s25simwan6 python3 /root/pr333/lan_installed_https.py serve 192.168.254.2 \
  --cert "$work/simwan6.crt" --key "$work/simwan6.key" \
  >/root/pr333/a3-https-bb2f.log 2>&1 &
sleep 1
ip netns exec s25simwan6 ss -ltn | grep '192.168.254.2'
python3 /root/pr333/lan_installed_https.py allow 192.168.254.2 --pin \
  "$(openssl x509 -in "$work/simwan6.crt" -outform DER | sha256sum | awk '{print $1}')"
echo "PR333_A3_ORDINARY_SERVE=PASS"
