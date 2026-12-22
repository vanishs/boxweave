#!/usr/bin/env python3
"""Recompute the installed LAN digest from the live a3w record.

Reads /var/lib/boxweave/scoped/lan-boundary.json, prints recorded and live
indexes from the nested Boundary object, and recomputes
nativePrepareStateDigest after zeroing Digest. Does not rewrite the
record or change policy.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")
DOMAIN = "lan-boundary-v1"


def marshal(obj) -> bytes:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"


def digest_of(record: dict) -> str:
    copy = json.loads(json.dumps(record))
    copy["Digest"] = ""
    payload = marshal(DOMAIN) + marshal(copy)
    return hashlib.sha256(payload).hexdigest()


def live_index(name: str) -> str:
    proc = subprocess.run(
        ["cat", f"/sys/class/net/{name}/ifindex"],
        text=True,
        capture_output=True,
        check=False,
    )
    return (proc.stdout or "").strip() or f"missing:{proc.returncode}"


def main() -> None:
    raw = RECORD.read_bytes()
    print("RECORD_SHA256", hashlib.sha256(raw).hexdigest(), "SIZE", len(raw), flush=True)
    record = json.loads(raw)
    boundary = record.get("Boundary") or {}
    print("STORED_DIGEST", record.get("Digest"), flush=True)
    print("OWNER", boundary.get("Owner"), flush=True)
    print("UPLINKS", boundary.get("Uplinks"), flush=True)
    print("PROTECTED", boundary.get("Protected"), flush=True)
    owner = (boundary.get("Owner") or {}).get("Name")
    uplink = ((boundary.get("Uplinks") or [{}])[0] or {}).get("Name")
    live_owner = live_index(owner) if owner else "none"
    live_uplink = live_index(uplink) if uplink else "none"
    print("LIVE_OWNER_INDEX", owner, live_owner, flush=True)
    print("LIVE_UPLINK_INDEX", uplink, live_uplink, flush=True)
    recorded_owner = str((boundary.get("Owner") or {}).get("Index"))
    recorded_uplink = str(((boundary.get("Uplinks") or [{}])[0] or {}).get("Index"))
    print("INDEX_MATCH", live_owner == recorded_owner and live_uplink == recorded_uplink, flush=True)
    recomputed = digest_of(record)
    print("RECOMPUTED", recomputed, flush=True)
    print("MATCH", recomputed == record.get("Digest"), flush=True)
    live = json.loads(json.dumps(record))
    if live.get("Boundary", {}).get("Uplinks") and live_uplink.isdigit():
        live["Boundary"]["Uplinks"][0]["Index"] = int(live_uplink)
    if live.get("Boundary", {}).get("Owner") and live_owner.isdigit():
        live["Boundary"]["Owner"]["Index"] = int(live_owner)
    print("LIVE_INDEX_RECOMPUTED", digest_of(live), flush=True)
    print("LIVE_MATCH_STORED", digest_of(live) == record.get("Digest"), flush=True)
    changed = json.loads(json.dumps(record))
    if changed.get("Boundary", {}).get("Uplinks"):
        changed["Boundary"]["Uplinks"][0]["Index"] = int(changed["Boundary"]["Uplinks"][0].get("Index") or 0) + 1
    print("INDEX_PLUS_ONE", digest_of(changed), flush=True)
    extra = json.loads(json.dumps(record))
    extra.setdefault("Boundary", {}).setdefault("Protected", []).append("192.0.2.0/24")
    print("EXTRA_PROTECTED", digest_of(extra), flush=True)
    print("PR333_A9_DIGEST_RECOMPUTE=OBSERVED", flush=True)


if __name__ == "__main__":
    main()
