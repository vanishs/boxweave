#!/bin/sh
# PR #333 A3 inspect whether this lab or its controller can host an ordinary
# LAN HTTPS endpoint outside the protected outer prefixes. Read-only.
set -eu
if [ "${1:-}" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab" >&2
  exit 2
fi
echo "HOST=$(hostname)"
echo "KVM=$(test -e /dev/kvm && echo yes || echo no)"
echo "===ADDR==="
ip -br addr
echo "===ROUTE4==="
ip -4 route
echo "===ROUTE6==="
ip -6 route
python3 - <<'PY'
import ipaddress, subprocess
protected = [
    ipaddress.ip_network("10.249.1.0/24"),
    ipaddress.ip_network("fd42:13bd:c9f1:24a3::/64"),
]
out = subprocess.check_output(["ip", "-br", "addr"], text=True)
ordinary = []
for line in out.splitlines():
    parts = line.split()
    if len(parts) < 3:
        continue
    iface = parts[0]
    for token in parts[2:]:
        try:
            iface_addr = ipaddress.ip_interface(token)
        except ValueError:
            continue
        addr = iface_addr.ip
        if addr.is_loopback or addr.is_link_local:
            continue
        blocked = any(addr in net for net in protected)
        hostish = iface.startswith("incusbr") or iface == "lo"
        print(f"ADDR iface={iface} addr={iface_addr} protected={blocked} host_bridge={hostish}")
        if addr.is_private and not blocked and not hostish:
            ordinary.append((iface, str(iface_addr)))
print("ORDINARY_CANDIDATES", ordinary)
print("A3_KVM", "yes" if __import__("os").path.exists("/dev/kvm") else "no")
PY
