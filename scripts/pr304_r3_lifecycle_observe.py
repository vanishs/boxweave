#!/usr/bin/env python3
"""R3-0/R3-1 lifecycle matrix: Create/Start/Stop/Delete/Peer observe windows.

Requires observe env on both boxweave and scoped-lifecycle services with
distinct BOXWEAVE_PR304_LAN_OBSERVE_LOG paths and SERVICE tags.

Usage: pr304_r3_lifecycle_observe.py <token-file> <label>
  label: A|B

For each mutation, records Ready-window deltas from both service logs between
before/after timestamps. Peer also binds peer_planning rows to original_id.
Does not claim packet equivalence.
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
from pr304_r3_ready_observe_lib import (
    EXPECTED_PHASES_PER_PEER,
    assert_peer_planning_bundle,
    require_int_delta,
    wait_rows_for_originals,
)

assert os.geteuid() == 0
assert len(sys.argv) == 3
token_path = pathlib.Path(sys.argv[1])
label = sys.argv[2]
assert label in ("A", "B")
token = token_path.read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

OUT = pathlib.Path("/root/pr304-r3")
LOGS = {
    "boxweave": OUT / "observe-ready-boxweave.jsonl",
    "scoped-lifecycle": OUT / "observe-ready-scoped.jsonl",
}
PREFIX = f"pr304-r3-life-{label.lower()}-"
KEY = f"pr304-r3-life-{label.lower()}-"
evidence: dict = {
    "label": label,
    "scope": "lifecycle_matrix_ready_windows",
    "ops": {},
    "windows": {},
    "phases": [],
    "cleanup_residuals": [],
}


def phase(name: str, **fields):
    row = {"name": name, "ts": time.time(), **fields}
    evidence["phases"].append(row)
    print("KA_R3_LIFE_PHASE=" + json.dumps(row, sort_keys=True, default=str), flush=True)


def read_log(path: pathlib.Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def sum_ready_deltas(rows: list[dict], *, t0_ns: int, t1_ns: int) -> dict[str, int]:
    totals: dict[str, int] = {}
    for row in rows:
        if row.get("kind") != "ready":
            continue
        ts = row.get("ts_unix_ns")
        if type(ts) is not int or ts < t0_ns or ts > t1_ns:
            continue
        delta = row.get("delta")
        if not isinstance(delta, dict):
            raise AssertionError("ready row delta missing")
        for k, v in delta.items():
            if type(v) is not int:
                raise AssertionError(f"ready delta[{k!r}] not int")
            totals[k] = totals.get(k, 0) + v
    return totals


def assert_b_globals_zero(totals: dict[str, int], *, label_w: str) -> None:
    for k in ("global_projects", "global_networks", "global_instances"):
        if k not in totals:
            # No Ready windows in this op — report unmeasured, not zero.
            raise AssertionError(f"{label_w}: {k} unmeasured (no ready rows)")
        if totals[k] != 0:
            raise AssertionError(f"{label_w}: {k}={totals[k]} want 0")


with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    assert m.host_status().get("ready") is True
    ops = evidence["ops"]
    boxes: dict[str, str] = {}

    def admit(tool: str, suffix: str, **args):
        key = KEY + suffix + "-" + uuid.uuid4().hex[:8]
        result = m.call(
            tool,
            dict(
                args,
                idempotency_key=key,
                work_ref="pr304/r3-life",
                agent_ref="pr304-r3",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        ops[suffix] = {"tool": tool, "operation_id": oid}
        return oid

    def wait(oid: str, seconds: float = 300) -> dict:
        return m.poll_operation(oid, seconds=seconds)

    def window(name: str, fn):
        for path in LOGS.values():
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.is_file():
                path.write_text("", encoding="utf-8")
        t0 = time.time_ns()
        result = fn()
        t1 = time.time_ns()
        per_svc = {}
        for svc, path in LOGS.items():
            totals = sum_ready_deltas(read_log(path), t0_ns=t0, t1_ns=t1)
            per_svc[svc] = totals
        evidence["windows"][name] = {
            "t0_ns": t0,
            "t1_ns": t1,
            "result": result,
            "ready_deltas": per_svc,
        }
        phase("window", name=name, ready_deltas=per_svc)
        if label == "B":
            # Require boxweave Ready windows for lifecycle mutations; scoped
            # may be silent for some ops — report unmeasured separately.
            bw = per_svc.get("boxweave") or {}
            if not bw:
                raise AssertionError(f"{name}: no boxweave ready rows in window")
            for k in ("global_projects", "global_networks", "global_instances"):
                require_int_delta(bw, k)
                if bw[k] != 0:
                    raise AssertionError(f"{name} boxweave {k}={bw[k]} want 0")
            sl = per_svc.get("scoped-lifecycle") or {}
            if sl:
                for k in ("global_projects", "global_networks", "global_instances"):
                    if k in sl and sl[k] != 0:
                        raise AssertionError(f"{name} scoped {k}={sl[k]} want 0")
            else:
                evidence["windows"][name]["scoped_unmeasured"] = True
        return result

    for path in LOGS.values():
        path.write_text("", encoding="utf-8")

    try:
        def create_a():
            oid = admit(
                "box_create",
                "create-a",
                name=PREFIX + "a",
                cpu=1,
                memory_mib=512,
                disk_gib=4,
                internet=True,
                start=True,
            )
            result = wait(oid, 300)
            if result.get("state") != "SUCCEEDED":
                raise AssertionError(result)
            box_id = result.get("box_id") or result.get("box_uuid")
            if not box_id:
                for res in result.get("resources", []) or []:
                    if res.get("type") == "box":
                        box_id = res.get("id")
                        break
            if not box_id:
                raise AssertionError(f"create missing box: {result}")
            boxes["a"] = str(box_id)
            wait(admit("box_wait_ready", "ready-a", box_id=boxes["a"]), 180)
            return {"box_id": boxes["a"], "operation_id": oid}

        window("create_start_a", create_a)

        def create_b():
            oid = admit(
                "box_create",
                "create-b",
                name=PREFIX + "b",
                cpu=1,
                memory_mib=512,
                disk_gib=4,
                internet=True,
                start=True,
            )
            result = wait(oid, 300)
            if result.get("state") != "SUCCEEDED":
                raise AssertionError(result)
            box_id = result.get("box_id") or result.get("box_uuid")
            if not box_id:
                for res in result.get("resources", []) or []:
                    if res.get("type") == "box":
                        box_id = res.get("id")
                        break
            boxes["b"] = str(box_id)
            wait(admit("box_wait_ready", "ready-b", box_id=boxes["b"]), 180)
            return {"box_id": boxes["b"], "operation_id": oid}

        window("create_start_b", create_b)

        def stop_a():
            oid = admit("box_stop", "stop-a", box_id=boxes["a"])
            result = wait(oid, 180)
            return {"operation_id": oid, "state": result.get("state")}

        window("stop_a", stop_a)

        def start_a():
            # box_create already started; use rebuild-less start via update? Prefer
            # box_start if advertised — fall back to wait_ready after create path.
            tools = {t["name"] for t in m.list_tools()}
            if "box_start" not in tools:
                raise AssertionError("box_start unavailable; cannot measure Start")
            oid = admit("box_start", "start-a", box_id=boxes["a"])
            result = wait(oid, 180)
            if result.get("state") != "SUCCEEDED":
                raise AssertionError(result)
            wait(admit("box_wait_ready", "ready-a2", box_id=boxes["a"]), 180)
            return {"operation_id": oid, "state": result.get("state")}

        window("start_a", start_a)

        def peer_grant_revoke():
            grant_oid = admit(
                "box_peer_set",
                "grant",
                source_box_id=boxes["a"],
                target_box_id=boxes["b"],
                allow=True,
            )
            grant = wait(grant_oid, 240)
            if grant.get("state") != "SUCCEEDED":
                raise AssertionError(grant)
            revoke_oid = admit(
                "box_peer_set",
                "revoke",
                source_box_id=boxes["a"],
                target_box_id=boxes["b"],
                allow=False,
            )
            revoke = wait(revoke_oid, 240)
            if revoke.get("state") != "SUCCEEDED":
                raise AssertionError(revoke)
            bound = wait_rows_for_originals(
                lambda: read_log(LOGS["boxweave"]),
                {"grant": grant_oid, "revoke": revoke_oid},
                expected_per=EXPECTED_PHASES_PER_PEER,
                timeout_s=45.0,
                poll_s=0.25,
            )
            if label == "B":
                assert_peer_planning_bundle(
                    label="B",
                    grant_rows=bound["grant"],
                    revoke_rows=bound["revoke"],
                )
            return {
                "grant": grant_oid,
                "revoke": revoke_oid,
                "planning_rows": {
                    "grant": len(bound["grant"]),
                    "revoke": len(bound["revoke"]),
                },
            }

        window("peer_grant_revoke", peer_grant_revoke)

        def delete_b():
            wait(admit("box_stop", "stop-b", box_id=boxes["b"]), 180)
            oid = admit("box_delete", "del-b", box_id=boxes["b"])
            result = wait(oid, 180)
            if result.get("state") != "SUCCEEDED":
                raise AssertionError(result)
            boxes.pop("b", None)
            return {"operation_id": oid}

        window("stop_delete_b", delete_b)

        phase("assert_ok", label=label)
    except Exception as exc:  # noqa: BLE001
        evidence["fatal_error"] = str(exc)
        phase("fatal", error=str(exc))
    finally:
        for lb, bid in list(boxes.items()):
            try:
                wait(admit("box_stop", "cleanup-stop-" + lb, box_id=bid), 180)
                wait(admit("box_delete", "cleanup-del-" + lb, box_id=bid), 180)
            except Exception as exc:  # noqa: BLE001
                residual = {"kind": "cleanup_box", "label": lb, "error": str(exc)}
                evidence["cleanup_residuals"].append(residual)
                phase("cleanup_residual", **residual)

path = OUT / f"r3-lifecycle-observe-{label}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_R3_LIFE_JSON=" + str(path), flush=True)
if evidence.get("cleanup_residuals"):
    print(
        "KA_R3_LIFE_CLEANUP_RESIDUAL count=" + str(len(evidence["cleanup_residuals"])),
        flush=True,
    )
if evidence.get("fatal_error"):
    print("KA_R3_LIFECYCLE_OBSERVE_FAIL label=" + label, flush=True)
    sys.exit(1)
print("KA_R3_LIFECYCLE_OBSERVE_PASS label=" + label, flush=True)
sys.exit(0)
