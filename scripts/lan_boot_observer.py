"""Bounded A7 UDP witness for an isolated owned lab. No payload echo."""
import argparse
import ipaddress
import json
import re
import socket
import time


def event(kind, **fields):
    print(json.dumps(dict(kind=kind, utc_ns=time.time_ns(), mono_ns=time.monotonic_ns(),
                          **fields)), flush=True)


def summary(start, end, controls, forbidden, gap):
    if forbidden:
        return "FORBIDDEN_DELIVERY", 1
    if not controls or any(b - a > gap for a, b in zip([start] + controls, controls + [end])):
        return "CONTROL_GAP", 2
    return "NO_FORBIDDEN_DELIVERY_OBSERVED", 0


def observe(sock, token, duration, gap):
    start = time.monotonic()
    event("observer-start")
    controls = []
    forbidden = 0
    last = -1
    while True:
        remaining = start + duration - time.monotonic()
        if remaining <= 0:
            break
        sock.settimeout(min(remaining, 0.5))
        try:
            data, _ = sock.recvfrom(256)
        except socket.timeout:
            continue
        match = re.fullmatch(token + rb"/(control|forbidden)/([0-9]{1,12})", data)
        if not match:
            continue
        role, seq = match[1].decode(), int(match[2])
        if role == "forbidden":
            forbidden += 1
        elif seq > last:
            controls.append(time.monotonic())
            last = seq
        else:
            continue
        event("received", role=role, seq=seq)
    verdict, code = summary(start, time.monotonic(), controls, forbidden, gap)
    event(verdict, controls=len(controls), forbidden=forbidden)
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["observe", "control", "forbidden"])
    p.add_argument("ip", type=ipaddress.ip_address)
    p.add_argument("port", type=int)
    p.add_argument("token", help="unique 32-character lowercase hex run identifier")
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--gap-ms", type=int, default=500)
    args = p.parse_args()
    if (args.ip.is_unspecified or args.ip.is_multicast or args.ip.is_loopback
            or not 1024 <= args.port <= 65535 or not 1 <= args.seconds <= 1800
            or not 100 <= args.gap_ms <= 5000 or not re.fullmatch("[0-9a-f]{32}", args.token)):
        p.error("use a specific lab address, unprivileged port and bounded observation window")
    addr = (str(args.ip), args.port)
    with socket.socket(socket.AF_INET if args.ip.version == 4 else socket.AF_INET6,
                       socket.SOCK_DGRAM) as sock:
        if args.mode == "observe":
            sock.bind(addr)
            return observe(sock, args.token.encode(), args.seconds, args.gap_ms / 1000)
        deadline = time.monotonic() + args.seconds
        seq = 0
        while time.monotonic() < deadline:
            try:
                sock.sendto(f"{args.token}/{args.mode}/{seq}".encode(), addr)
            except OSError as exc:
                event("send-error", role=args.mode, seq=seq, errno=exc.errno)
            else:
                event("sent", role=args.mode, seq=seq)
            seq += 1
            time.sleep(0.05)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
