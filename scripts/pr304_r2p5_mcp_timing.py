#!/usr/bin/env python3
"""R2-P5 MCP N=2/8 timing: measured grant/revoke cycles on activated topology.

Requires root on an activated topology-lan-v1 product lab, private token,
mcp_testkit on PYTHONPATH, and boxweave.service running.

Usage: pr304_r2p5_mcp_timing.py <token-file> <N> [cycles]
  N: 2 or 8 member Boxes
  cycles: measured grant/revoke cycles after one warmup (default 5)

Writes evidence under /root/pr304-r2p5/. Exits nonzero on unmet asserts.
Records absolute whole-operation latency samples; planning observe rows
are optional when BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1 is enabled.
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import statistics
import sys
import time
import uuid

from mcp_testkit import LoopbackMCP, MCPToolError

assert os.geteuid() == 0
assert len(sys.argv) in (3, 4)
token_path = pathlib.Path(sys.argv[1])
n = int(sys.argv[2])
cycles = int(sys.argv[3]) if len(sys.argv) == 4 else 5
assert n in (2, 8), "N must be 2 or 8"
assert cycles >= 5, "need at least 5 measured cycles"
assert token_path.is_file() and token_path.stat().st_mode & 0o077 == 0
token = token_path.read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

uid = pwd.getpwnam("boxweave").pw_uid
project = "user-" + str(uid)
policy_path = pathlib.Path(
    "/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"
)
assert policy_path.is_file()
installed = json.loads(policy_path.read_text(encoding="utf-8"))
assert installed.get("identity") == "topology-lan-v1"

OUT = pathlib.Path("/root/pr304-r2p5")
OUT.mkdir(parents=True, exist_ok=True)
PREFIX = "pr304-r2p5-t-"
KEY = "pr304-r2p5-t-"
evidence: dict = {
    "n": n,
    "cycles_measured": cycles,
    "warmup_cycles": 1,
    "policy": installed.get("identity"),
    "ops": {},
    "boxes": {},
    "samples": [],
    "summary": {},
    "phases": [],
}


def phase(name: str, **fields):
    row = {"name": name, "ts": time.time(), **fields}
    evidence["phases"].append(row)
    print("KA_R2P5_TIMING_PHASE=" + json.dumps(row, sort_keys=True, default=str), flush=True)


def summarize(values: list[float]) -> dict:
    if not values:
        return {}
    return {
        "count": len(values),
        "min_ms": round(min(values) * 1000, 3),
        "max_ms": round(max(values) * 1000, 3),
        "median_ms": round(statistics.median(values) * 1000, 3),
        "mean_ms": round(statistics.fmean(values) * 1000, 3),
        "samples_ms": [round(v * 1000, 3) for v in values],
    }


with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project
    ops = evidence["ops"]
    boxes = evidence["boxes"]

    def admit(tool: str, suffix: str, **args):
        key = KEY + f"n{n}-" + suffix + "-" + uuid.uuid4().hex[:8]
        try:
            result = m.call(
                tool,
                dict(
                    args,
                    idempotency_key=key,
                    work_ref="pr304/r2p5-timing",
                    agent_ref="pr304-r2-p5",
                ),
            ).structured
        except MCPToolError as exc:
            ops[suffix] = {"tool": tool, "admit_error": str(exc)}
            raise
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        ops[suffix] = {"tool": tool, "operation_id": oid}
        return oid

    def wait(oid: str, seconds: float = 300) -> dict:
        try:
            return m.poll_operation(oid, seconds=seconds)
        except Exception as exc:  # noqa: BLE001
            return {"state": "FAILED", "error": str(exc), "operation_id": oid}

    def create_box(label: str, name: str) -> str:
        oid = admit(
            "box_create",
            "create-" + label,
            name=name,
            cpu=1,
            memory_mib=512,
            disk_gib=4,
            internet=True,
            start=True,
        )
        result = wait(oid, 300)
        st = result.get("state")
        box_id = result.get("box_id") or result.get("box_uuid")
        if not box_id:
            for res in result.get("resources", []) or []:
                if res.get("type") == "box" and res.get("role") in ("created", "affected"):
                    box_id = res.get("id")
                    break
        ops["create-" + label]["wait_state"] = st
        ops["create-" + label]["box_id"] = box_id
        if st != "SUCCEEDED" or not box_id:
            raise AssertionError(f"create {label} failed: {result}")
        wait(admit("box_wait_ready", "ready-" + label, box_id=box_id), 180)
        boxes[label] = str(box_id)
        return str(box_id)

    def peer_transition(label: str, src: str, dst: str, *, allow: bool) -> dict:
        t0 = time.perf_counter()
        oid = admit(
            "box_peer_set",
            label,
            source_box_id=src,
            target_box_id=dst,
            allow=allow,
        )
        result = wait(oid, 240)
        elapsed = time.perf_counter() - t0
        row = {
            "state": result.get("state"),
            "error": result.get("error"),
            "error_class": result.get("error_class"),
            "operation_id": oid,
            "whole_op_s": elapsed,
        }
        ops[label]["result"] = row
        if row["state"] != "SUCCEEDED":
            raise AssertionError(f"peer {label}: {row}")
        return row

    def product_stop_delete(box_id: str, label: str) -> None:
        stop = wait(admit("box_stop", label + "-stop", box_id=box_id), 180)
        if stop.get("state") not in ("SUCCEEDED", "FAILED"):
            raise AssertionError(f"stop {label}: {stop}")
        dele = wait(admit("box_delete", label + "-del", box_id=box_id), 180)
        if dele.get("state") != "SUCCEEDED":
            raise AssertionError(f"delete {label}: {dele}")

    names = [PREFIX + f"n{n}-{i}" for i in range(n)]
    try:
        for i, name in enumerate(names):
            create_box(chr(ord("a") + i), name)
        phase("members_ready", n=n, box_ids=dict(boxes))

        # Warmup cycle (not counted in measured samples).
        warm_g = peer_transition("warmup-grant", boxes["a"], boxes["b"], allow=True)
        warm_r = peer_transition("warmup-revoke", boxes["a"], boxes["b"], allow=False)
        phase(
            "warmup_done",
            grant_ms=round(warm_g["whole_op_s"] * 1000, 3),
            revoke_ms=round(warm_r["whole_op_s"] * 1000, 3),
        )

        grant_samples: list[float] = []
        revoke_samples: list[float] = []
        for i in range(cycles):
            g = peer_transition(f"grant-{i}", boxes["a"], boxes["b"], allow=True)
            r = peer_transition(f"revoke-{i}", boxes["a"], boxes["b"], allow=False)
            grant_samples.append(float(g["whole_op_s"]))
            revoke_samples.append(float(r["whole_op_s"]))
            sample = {
                "i": i,
                "grant_op": g["operation_id"],
                "revoke_op": r["operation_id"],
                "grant_s": g["whole_op_s"],
                "revoke_s": r["whole_op_s"],
            }
            evidence["samples"].append(sample)
            print(
                "KA_R2P5_TIMING_SAMPLE="
                + json.dumps(
                    {
                        "n": n,
                        "i": i,
                        "grant_ms": round(g["whole_op_s"] * 1000, 3),
                        "revoke_ms": round(r["whole_op_s"] * 1000, 3),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )

        evidence["summary"] = {
            "grant": summarize(grant_samples),
            "revoke": summarize(revoke_samples),
        }
        phase("measured_done", summary=evidence["summary"])
    except Exception as exc:  # noqa: BLE001
        evidence["fatal_error"] = str(exc)
        phase("fatal", error=str(exc))
    finally:
        if boxes.get("a") and boxes.get("b"):
            try:
                peer_transition("cleanup-revoke", boxes["a"], boxes["b"], allow=False)
            except Exception as exc:  # noqa: BLE001
                phase("cleanup_revoke_error", error=str(exc))
        for label, bid in list(boxes.items()):
            try:
                product_stop_delete(str(bid), "cleanup-" + label)
            except Exception as exc:  # noqa: BLE001
                phase("cleanup_error", label=label, box_id=bid, error=str(exc))

path = OUT / f"r2p5-mcp-timing-n{n}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_R2P5_TIMING_JSON=" + str(path), flush=True)
print(
    "KA_R2P5_TIMING_SUMMARY="
    + json.dumps(
        {
            "n": n,
            "fatal_error": evidence.get("fatal_error"),
            "summary": evidence.get("summary"),
            "samples": len(evidence.get("samples") or []),
        },
        sort_keys=True,
    ),
    flush=True,
)
if evidence.get("fatal_error"):
    print("KA_R2P5_MCP_TIMING_FAIL n=" + str(n), flush=True)
    sys.exit(1)
if len(evidence.get("samples") or []) != cycles:
    print("KA_R2P5_MCP_TIMING_FAIL incomplete samples n=" + str(n), flush=True)
    sys.exit(1)
print("KA_R2P5_MCP_TIMING_PASS n=" + str(n), flush=True)
sys.exit(0)
