#!/usr/bin/env python3
"""Ka real MCP Peer grant/revoke timing for N Boxes under current Ready mode.

Usage: pr304_ka_real_peer_timing.py <token-file> <N>
Creates/reuses pr304-ka-ro-0..N-1 (256MiB), times star grant then revoke from 0→i.
Writes /root/pr304-ka-delivery/real-peer-timing-n{N}.json
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import sys
import time
import uuid

from mcp_testkit import LoopbackMCP

assert os.geteuid() == 0
assert len(sys.argv) == 3
token_path = pathlib.Path(sys.argv[1])
n = int(sys.argv[2])
assert n in (2, 8)
assert token_path.is_file() and token_path.stat().st_mode & 0o077 == 0
token = token_path.read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

uid = pwd.getpwnam("boxweave").pw_uid
project = "user-" + str(uid)
OUT = pathlib.Path("/root/pr304-ka-delivery")
OUT.mkdir(parents=True, exist_ok=True)
PREFIX = "pr304-ka-ro-"
KEY = "pr304-ka-realops-"
c2 = os.environ.get("BOXWEAVE_PR304_LAN_C2") == "1"
evidence: dict = {
    "n": n,
    "c2_env": c2,
    "project": project,
    "boxes": {},
    "grants": [],
    "revokes": [],
    "create_ms": [],
}


with LoopbackMCP(token=token, timeout=120, allow_mutations=True) as m:
    def admit(tool: str, **args):
        key = KEY + uuid.uuid4().hex
        return m.call(
            tool,
            dict(args, idempotency_key=key, work_ref="pr304/ka-realops", agent_ref="pr304-ka"),
        ).structured

    def wait(oid: str, seconds: float = 300) -> dict:
        return m.poll_operation(oid, seconds=seconds)

    # Map existing + create missing.
    listed = m.call("box_list", {"limit": 50}).structured.get("boxes") or []
    by_name = {b.get("name"): b for b in listed}
    ids: list[str] = []
    for i in range(n):
        name = PREFIX + str(i)
        if name in by_name:
            bid = by_name[name]["box_id"]
            if by_name[name].get("native_state") != "Running":
                wait(admit("box_start", box_id=bid)["operation_id"], 180)
                wait(admit("box_wait_ready", box_id=bid)["operation_id"], 180)
            ids.append(bid)
            evidence["boxes"][name] = bid
            continue
        t0 = time.perf_counter()
        r = admit(
            "box_create",
            name=name,
            cpu=1,
            memory_mib=256,
            disk_gib=3,
            internet=True,
            start=True,
        )
        result = wait(r["operation_id"], 300)
        assert result.get("state") == "SUCCEEDED", result
        bid = result.get("box_id") or result.get("box_uuid")
        if not bid:
            for res in result.get("resources", []) or []:
                if res.get("type") == "box":
                    bid = res.get("id")
                    break
        assert bid
        wait(admit("box_wait_ready", box_id=bid)["operation_id"], 180)
        evidence["create_ms"].append(int((time.perf_counter() - t0) * 1000))
        evidence["boxes"][name] = str(bid)
        ids.append(str(bid))
        print("KA_REALOPS_CREATED=" + name + ":" + str(bid), flush=True)

    src = ids[0]
    # Warm: ensure no leftover grants from prior runs (best-effort revoke).
    for dst in ids[1:]:
        r = admit("box_peer_set", source_box_id=src, target_box_id=dst, allow=False)
        wait(r["operation_id"], 240)

    t_all = time.perf_counter()
    for dst in ids[1:]:
        t0 = time.perf_counter()
        r = admit("box_peer_set", source_box_id=src, target_box_id=dst, allow=True)
        result = wait(r["operation_id"], 240)
        ms = int((time.perf_counter() - t0) * 1000)
        row = {"op": r["operation_id"], "state": result.get("state"), "ms": ms, "allow": True}
        evidence["grants"].append(row)
        print("KA_REALOPS_GRANT=" + json.dumps(row, sort_keys=True), flush=True)
        assert result.get("state") == "SUCCEEDED", result

    for dst in ids[1:]:
        t0 = time.perf_counter()
        r = admit("box_peer_set", source_box_id=src, target_box_id=dst, allow=False)
        result = wait(r["operation_id"], 240)
        ms = int((time.perf_counter() - t0) * 1000)
        row = {"op": r["operation_id"], "state": result.get("state"), "ms": ms, "allow": False}
        evidence["revokes"].append(row)
        print("KA_REALOPS_REVOKE=" + json.dumps(row, sort_keys=True), flush=True)
        assert result.get("state") == "SUCCEEDED", result

    evidence["star_grant_revoke_ms"] = int((time.perf_counter() - t_all) * 1000)
    evidence["grant_ms_sum"] = sum(x["ms"] for x in evidence["grants"])
    evidence["revoke_ms_sum"] = sum(x["ms"] for x in evidence["revokes"])
    evidence["grant_ms_avg"] = int(evidence["grant_ms_sum"] / max(1, len(evidence["grants"])))
    evidence["revoke_ms_avg"] = int(evidence["revoke_ms_sum"] / max(1, len(evidence["revokes"])))

path = OUT / f"real-peer-timing-n{n}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_REALOPS_JSON=" + str(path), flush=True)
print(
    "KA_REALOPS_SUMMARY="
    + json.dumps(
        {
            "n": n,
            "c2_env": c2,
            "grants": len(evidence["grants"]),
            "revokes": len(evidence["revokes"]),
            "grant_ms_avg": evidence["grant_ms_avg"],
            "revoke_ms_avg": evidence["revoke_ms_avg"],
            "star_grant_revoke_ms": evidence["star_grant_revoke_ms"],
        },
        sort_keys=True,
    ),
    flush=True,
)
print("KA_REALOPS_DONE n=" + str(n), flush=True)
