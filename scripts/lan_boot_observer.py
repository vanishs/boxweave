"""Bounded A7 UDP witness for an isolated owned lab. No payload echo."""
import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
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


def observe(sock, token, duration, gap, *, run=None, control_source=None):
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    event("observer-start", run=run, control_source=control_source, duration=duration,
          receiver_boot=hashlib.sha256(boot.encode()).hexdigest())
    # Measure the full requested window after publishing the start event.
    start = time.monotonic()
    controls = []
    forbidden = 0
    last = -1
    while True:
        remaining = start + duration - time.monotonic()
        if remaining <= 0:
            break
        sock.settimeout(min(remaining, 0.5))
        try:
            data, peer = sock.recvfrom(256)
        except socket.timeout:
            continue
        match = re.fullmatch(token + rb"/(control|forbidden)/([0-9]{1,12})", data)
        if not match:
            continue
        role, seq = match[1].decode(), int(match[2])
        if role == "forbidden":
            forbidden += 1
        elif control_source is not None and peer[0] != control_source:
            continue
        elif seq > last:
            controls.append(time.monotonic())
            last = seq
        else:
            continue
        event("received", role=role, seq=seq, run=run)
    verdict, code = summary(start, time.monotonic(), controls, forbidden, gap)
    event(verdict, controls=len(controls), forbidden=forbidden, run=run)
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["observe", "control", "forbidden"])
    p.add_argument("ip", type=ipaddress.ip_address)
    p.add_argument("port", type=int)
    p.add_argument("token", help="unique 32-character lowercase hex run identifier")
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--gap-ms", type=int, default=500)
    p.add_argument("--control-source", type=ipaddress.ip_address,
                   help="only count controls from this independent client as seen by the receiver")
    args = p.parse_args()
    source = args.control_source
    if source is not None and (args.mode != "observe" or source == args.ip or source.is_loopback
                               or source.is_unspecified or source.is_multicast or source.version != args.ip.version):
        p.error("use a distinct control source of the same address family on the observer")
    if (args.ip.is_unspecified or args.ip.is_multicast or args.ip.is_loopback
            or not 1024 <= args.port <= 65535 or not 1 <= args.seconds <= 1800
            or not 100 <= args.gap_ms <= 5000 or not re.fullmatch("[0-9a-f]{32}", args.token)):
        p.error("use a specific lab address, unprivileged port and bounded observation window")
    addr = (str(args.ip), args.port)
    run = hashlib.sha256(f"{args.token}/{args.ip}/{args.port}".encode()).hexdigest()
    with socket.socket(socket.AF_INET if args.ip.version == 4 else socket.AF_INET6,
                       socket.SOCK_DGRAM) as sock:
        if args.mode == "observe":
            sock.bind(addr)
            return observe(sock, args.token.encode(), args.seconds, args.gap_ms / 1000,
                           run=run, control_source=str(source) if source else None)
        deadline = time.monotonic() + args.seconds
        seq = 0
        while time.monotonic() < deadline:
            try:
                sock.sendto(f"{args.token}/{args.mode}/{seq}".encode(), addr)
            except OSError as exc:
                event("send-error", role=args.mode, seq=seq, errno=exc.errno, run=run)
            else:
                event("sent", role=args.mode, seq=seq, run=run)
            seq += 1
            time.sleep(0.05)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
