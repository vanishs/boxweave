#!/usr/bin/env python3
"""R3-0/R3-1: measure Ready observation counters on an activated lab.

Requires root, BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1 on boxweave.service,
topology-lan-v1 Ready with sealed inventory, and mcp_testkit on PYTHONPATH.

Usage: pr304_r3_ready_observe.py <token-file> <label>
  label: A|B (recorded in evidence only)

Creates two Boxes, runs one Peer grant+revoke, prints observe deltas and
asserts sealed Ready R3-1 profile when label=B (zero global enumerations).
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

from mcp_testkit import LoopbackMCP, MCPToolError

assert os.geteuid() == 0
assert len(sys.argv) == 3
token_path = pathlib.Path(sys.argv[1])
label = sys.argv[2]
assert label in ("A", "B")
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

OUT = pathlib.Path("/root/pr304-r3")
OUT.mkdir(parents=True, exist_ok=True)
OBS_LOG = pathlib.Path(
    os.environ.get(
        "BOXWEAVE_PR304_LAN_OBSERVE_LOG",
        str(OUT / "observe-ready.jsonl"),
    )
)
PREFIX = f"pr304-r3-{label.lower()}-"
KEY = f"pr304-r3-{label.lower()}-"
evidence: dict = {
    "label": label,
    "policy": installed.get("identity"),
    "inventory_sealed": bool(installed.get("inventory_sealed")),
    "observe_log": str(OBS_LOG),
    "ops": {},
    "boxes": {},
    "phases": [],
}


def phase(name: str, **fields):
    row = {"name": name, "ts": time.time(), **fields}
    evidence["phases"].append(row)
    print("KA_R3_OBS_PHASE=" + json.dumps(row, sort_keys=True, default=str), flush=True)


def read_log_rows() -> list[dict]:
    if not OBS_LOG.is_file():
        return []
    rows = []
    for line in OBS_LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    ops = evidence["ops"]
    boxes = evidence["boxes"]

    def admit(tool: str, suffix: str, **args):
        key = KEY + suffix + "-" + uuid.uuid4().hex[:8]
        result = m.call(
            tool,
            dict(
                args,
                idempotency_key=key,
                work_ref="pr304/r3-observe",
                agent_ref="pr304-r3",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        ops[suffix] = {"tool": tool, "operation_id": oid}
        return oid

    def wait(oid: str, seconds: float = 300) -> dict:
        return m.poll_operation(oid, seconds=seconds)

    def create_box(label_b: str, name: str) -> str:
        oid = admit(
            "box_create",
            "create-" + label_b,
            name=name,
            cpu=1,
            memory_mib=512,
            disk_gib=4,
            internet=True,
            start=True,
        )
        result = wait(oid, 300)
        box_id = result.get("box_id") or result.get("box_uuid")
        if not box_id:
            for res in result.get("resources", []) or []:
                if res.get("type") == "box":
                    box_id = res.get("id")
                    break
        if result.get("state") != "SUCCEEDED" or not box_id:
            raise AssertionError(f"create {label_b}: {result}")
        wait(admit("box_wait_ready", "ready-" + label_b, box_id=box_id), 180)
        boxes[label_b] = str(box_id)
        return str(box_id)

    def peer(label_p: str, src: str, dst: str, *, allow: bool) -> dict:
        oid = admit(
            "box_peer_set",
            label_p,
            source_box_id=src,
            target_box_id=dst,
            allow=allow,
        )
        result = wait(oid, 240)
        if result.get("state") != "SUCCEEDED":
            raise AssertionError(f"peer {label_p}: {result}")
        return {"operation_id": oid, "state": result.get("state")}

    if OBS_LOG.is_file():
        OBS_LOG.write_text("", encoding="utf-8")
    else:
        OBS_LOG.parent.mkdir(parents=True, exist_ok=True)
        OBS_LOG.write_text("", encoding="utf-8")

    try:
        create_box("a", PREFIX + "a")
        create_box("b", PREFIX + "b")
        before = len(read_log_rows())
        grant = peer("grant", boxes["a"], boxes["b"], allow=True)
        time.sleep(0.5)
        revoke = peer("revoke", boxes["a"], boxes["b"], allow=False)
        time.sleep(0.5)
        rows = read_log_rows()[before:]
        evidence["observe_rows"] = rows
        phase("peer_done", grant=grant, revoke=revoke, rows=len(rows))
        # Summarize deltas from planning JSONL when present.
        deltas = [r.get("delta") or {} for r in rows]
        evidence["deltas"] = deltas
        if label == "B":
            for i, d in enumerate(deltas):
                for k in (
                    "global_projects",
                    "global_networks",
                    "global_instances",
                    "workload_snapshots",
                ):
                    if int(d.get(k, 0)) != 0:
                        raise AssertionError(f"B row[{i}] {k}={d.get(k)} want 0")
                if int(d.get("owned_boundary", 0)) < 1:
                    raise AssertionError(f"B row[{i}] owned_boundary missing: {d}")
        phase("assert_ok", label=label)
    except Exception as exc:  # noqa: BLE001
        evidence["fatal_error"] = str(exc)
        phase("fatal", error=str(exc))
    finally:
        if boxes.get("a") and boxes.get("b"):
            try:
                peer("cleanup-revoke", boxes["a"], boxes["b"], allow=False)
            except Exception as exc:  # noqa: BLE001
                phase("cleanup_revoke_error", error=str(exc))
        for lb, bid in list(boxes.items()):
            try:
                wait(admit("box_stop", "stop-" + lb, box_id=bid), 180)
                wait(admit("box_delete", "del-" + lb, box_id=bid), 180)
            except Exception as exc:  # noqa: BLE001
                phase("cleanup_error", label=lb, error=str(exc))

path = OUT / f"r3-ready-observe-{label}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_R3_OBS_JSON=" + str(path), flush=True)
if evidence.get("fatal_error"):
    print("KA_R3_READY_OBSERVE_FAIL label=" + label, flush=True)
    sys.exit(1)
print("KA_R3_READY_OBSERVE_PASS label=" + label, flush=True)
sys.exit(0)
