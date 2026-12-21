"""Read-only L1 route diagnosis for the nested A3/A10 installed lab."""
import argparse
import ipaddress
import json
from pathlib import Path
import subprocess


def check(record, project, guest, target, lookup):
    b = record["Boundary"]
    owner = b["Owner"]["Name"]
    uplink, = b["Uplinks"]
    if project != b["Project"] or not owner or not uplink["Name"] or owner == uplink["Name"]:
        raise ValueError("wrong project or ambiguous exit")
    if guest.version != target.version or not target.is_global or target.is_multicast:
        raise ValueError("use one address family and a public unicast target")
    interface = ipaddress.ip_interface(b["Gateway" + str(guest.version)])
    if (guest not in interface.network or guest in (interface.ip, interface.network.network_address)
            or (guest.version == 4 and guest == interface.network.broadcast_address)):
        raise ValueError("source must be a guest on the reviewed bridge")
    if (target in interface.network or str(target) in (b.get("Host") or [])
            or any(target in ipaddress.ip_network(p) for p in b["Protected"] or [])):
        raise ValueError("destination is inside the protected boundary")
    route, = lookup(["ip", "-j", "-" + str(guest.version), "route", "get",
                     str(target), "from", str(guest), "iif", owner])
    if (route.get("type", "unicast") != "unicast" or not route.get("dev")
            or route.get("iif") != owner or ipaddress.ip_address(route["dst"]) != target
            or ipaddress.ip_address(route["from"]) != guest):
        raise ValueError("incomplete or inconsistent forwarded route")
    return uplink["Name"], route["dev"]


def routes(argv):
    return json.loads(subprocess.check_output(argv, timeout=5, text=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("guest", type=ipaddress.ip_address)
    parser.add_argument("target", type=ipaddress.ip_address)
    args = parser.parse_args()
    path = Path("/var/lib/boxweave/scoped/lan-boundary.json")
    record = json.loads(path.read_bytes())
    expected, actual = check(record, args.project, args.guest, args.target, routes)
    print("REVIEWED_EXIT", expected, "FORWARDED_ROUTE", actual)
    if expected != actual:
        print("EXIT_MISMATCH")
        return 2
    print("EXIT_MATCH_ROUTE_ONLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
