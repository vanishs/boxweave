#!/bin/sh
# Start the pinned ordinary-LAN HTTPS responder on the d1f5cb76 A3 lab.
# Binds only 192.168.254.2 inside the owned namespace. Does not change policy.
set -eu

if [ "${1:-}" != "--exact-ordinary-lan-lab" ]; then
  echo "usage: $0 --exact-ordinary-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
test "$(sha256sum /root/pr333/lan_installed_https.py | awk '{print $1}')" = \
  "f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c"
test "$(stat -c %a /root/pr333/lan_installed_https.py)" = 755
test -f /root/pr333/a3-ordinary-lan/simwan6.crt
test -f /root/pr333/a3-ordinary-lan/simwan6.key
ip -n s25simwan6 -4 addr show s25s6edge | grep -q '192.168.254.2/30'
if pgrep -f 'lan_installed_https.py serve 192.168.254.2' >/dev/null 2>&1; then
  echo "ordinary LAN HTTPS responder already running" >&2
  exit 1
fi
umask 077
nohup ip netns exec s25simwan6 python3 /root/pr333/lan_installed_https.py serve 192.168.254.2 \
  --cert /root/pr333/a3-ordinary-lan/simwan6.crt \
  --key /root/pr333/a3-ordinary-lan/simwan6.key \
  >/root/pr333/a3-https.log 2>&1 &
echo $! >/root/pr333/a3-https.pid
sleep 1
test -s /root/pr333/a3-https.pid
kill -0 "$(cat /root/pr333/a3-https.pid)"
python3 - <<'PY'
import hashlib, subprocess
der = subprocess.check_output(
    ["openssl", "x509", "-in", "/root/pr333/a3-ordinary-lan/simwan6.crt", "-outform", "DER"]
)
print("LAN_PIN", hashlib.sha256(der).hexdigest())
PY
python3 /root/pr333/lan_installed_https.py allow 192.168.254.2 --pin "$(python3 - <<'PY'
import hashlib, subprocess
der = subprocess.check_output(
    ["openssl", "x509", "-in", "/root/pr333/a3-ordinary-lan/simwan6.crt", "-outform", "DER"]
)
print(hashlib.sha256(der).hexdigest())
PY
)"
echo "PR333_A3_HTTPS_SERVE=PASS"
