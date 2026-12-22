#!/bin/sh
# Restart the A3 ordinary-LAN HTTPS responder with the current stream-capable helper.
# Does not change LAN policy, protected prefixes, or the installed controller.
set -eu

if [ "${1:-}" != "--exact-ordinary-lan-lab" ]; then
  echo "usage: $0 --exact-ordinary-lan-lab" >&2
  exit 2
fi

test "$(id -u)" = 0
HELPER=/root/pr333/lan_installed_https_bb2f.py
test -f "$HELPER"
EXPECT=f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c
SHA=$(sha256sum "$HELPER" | awk '{print $1}')
test "$SHA" = "$EXPECT"
chmod 0755 "$HELPER"
test -f /root/pr333/a3-ordinary-lan/simwan6.crt
test -f /root/pr333/a3-ordinary-lan/simwan6.key
ip netns exec s25simwan6 ip -4 addr show | grep -q '192.168.254.2'

if [ -f /root/pr333/a3-https.pid ]; then
  old=$(cat /root/pr333/a3-https.pid)
  if [ -n "$old" ] && [ -r "/proc/$old/cmdline" ]; then
    cmd=$(tr '\0' ' ' < "/proc/$old/cmdline")
    echo "OLD_HTTPS $old $cmd"
    case "$cmd" in
      *lan_installed_https.py*serve*192.168.254.2*) kill "$old" || true ;;
      *) echo "unexpected HTTPS pid command, refuse kill" >&2; exit 1 ;;
    esac
    sleep 1
  fi
fi

# Stop any leftover stream-capable responder on the same pin and port.
if ss -lntp | grep -q '192.168.254.2:8443'; then
  echo "HTTPS port still bound after stop" >&2
  ss -lntp | grep '192.168.254.2:8443' || true
  exit 1
fi

nohup ip netns exec s25simwan6 python3 "$HELPER" serve 192.168.254.2 \
  --cert /root/pr333/a3-ordinary-lan/simwan6.crt \
  --key /root/pr333/a3-ordinary-lan/simwan6.key \
  >/root/pr333/a3-https-bb2f.log 2>&1 &
echo $! > /root/pr333/a3-https-bb2f.pid
sleep 1
PIN=$(openssl x509 -in /root/pr333/a3-ordinary-lan/simwan6.crt -outform DER | sha256sum | awk '{print $1}')
python3 "$HELPER" allow 192.168.254.2 --pin "$PIN"
echo "PR333_A3_HTTPS_RESTART=PASS pin=$PIN helper=$SHA"
