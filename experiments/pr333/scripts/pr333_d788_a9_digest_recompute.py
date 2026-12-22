#!/usr/bin/env python3
"""Recompute the installed LAN digest from the live a3w record.

Reads /var/lib/boxweave/scoped/lan-boundary.json, prints recorded and live
indexes, and recomputes nativePrepareStateDigest after zeroing Digest.
Does not rewrite the record or change policy.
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
    print("STORED_DIGEST", record.get("Digest"), flush=True)
    print("OWNER", record.get("Owner"), flush=True)
    print("UPLINKS", record.get("Uplinks"), flush=True)
    print("PROTECTED", record.get("Protected"), flush=True)
    owner = (record.get("Owner") or {}).get("Name")
    uplink = ((record.get("Uplinks") or [{}])[0] or {}).get("Name")
    print("LIVE_OWNER_INDEX", owner, live_index(owner) if owner else "none", flush=True)
    print("LIVE_UPLINK_INDEX", uplink, live_index(uplink) if uplink else "none", flush=True)
    recomputed = digest_of(record)
    print("RECOMPUTED", recomputed, flush=True)
    print("MATCH", recomputed == record.get("Digest"), flush=True)
    changed = json.loads(json.dumps(record))
    if changed.get("Uplinks"):
        changed["Uplinks"][0]["Index"] = int(changed["Uplinks"][0].get("Index") or 0) + 1
    print("INDEX_PLUS_ONE", digest_of(changed), flush=True)
    extra = json.loads(json.dumps(record))
    extra.setdefault("Protected", []).append("192.0.2.0/24")
    print("EXTRA_PROTECTED", digest_of(extra), flush=True)
    print("PR333_A9_DIGEST_RECOMPUTE=OBSERVED", flush=True)


if __name__ == "__main__":
    main()
