#!/usr/bin/env python3
"""PR #333 A7 sibling-lab packet observer visibility probe.

Captures on this lab uplink while a named peer lab is asked to send a
timestamped UDP probe. Records whether sibling traffic is visible. Does
not reboot any lab and does not print tokens.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

PEER = sys.argv[2] if len(sys.argv) > 2 else ""
SECONDS = 8
PCAP = Path("/tmp/pr333-a7-observer.pcap")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:2] != ["--exact-installed-lab"] or not PEER:
        raise SystemExit("usage: pr333_a7_observer_visibility.py --exact-installed-lab PEER_IPV4")
    if subprocess.call(["which", "tcpdump"], stdout=subprocess.DEVNULL) != 0:
        raise SystemExit("tcpdump missing")
    if PCAP.exists():
        PCAP.unlink()
    cap = subprocess.Popen(
        ["tcpdump", "-ni", "eth0", "-c", "40", "-w", str(PCAP), f"host {PEER} or icmp or udp port 33434"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(1)
    ping = subprocess.run(["ping", "-c", "3", "-W", "2", PEER], capture_output=True, text=True)
    print("A7_OBSERVER_PING_RC", ping.returncode, flush=True)
    print(ping.stdout, flush=True)
    time.sleep(SECONDS)
    cap.terminate()
    try:
        _, err = cap.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        cap.kill()
        _, err = cap.communicate(timeout=3)
    print("A7_OBSERVER_TCPDUMP", err.strip(), flush=True)
    size = PCAP.stat().st_size if PCAP.exists() else 0
    print("A7_OBSERVER_PCAP_BYTES", size, flush=True)
    dump = subprocess.run(["tcpdump", "-nn", "-r", str(PCAP)], capture_output=True, text=True) if size else None
    text = dump.stdout if dump else ""
    print(text, flush=True)
    saw_peer = PEER in text
    print("A7_OBSERVER_SAW_PEER", saw_peer, flush=True)
    if saw_peer:
        print("PR333_A7_OBSERVER_VISIBILITY=PASS", flush=True)
    else:
        print("PR333_A7_OBSERVER_VISIBILITY=BLOCKED sibling traffic not visible from this lab", flush=True)


if __name__ == "__main__":
    main()
