#!/usr/bin/env python3
"""R3-0/R3-1 lifecycle matrix: Create/Start/Stop/Delete/Peer observe windows.

Requires observe env on both boxweave and scoped-lifecycle services with
distinct BOXWEAVE_PR304_LAN_OBSERVE_LOG paths and SERVICE tags (see
pr304_r3_lifecycle_observe.sh). Ready admission is emitted by
scoped-lifecycle; MCP may be unmeasured for the same window.

Ka 7830260712:
  - Expected Ready services per op; missing expected evidence cannot PASS.
  - Empty Ready is N/A only with path proof (Stop/Start); not measured 0.
  - Validate each Ready row before summing; isolate serial windows.
  - Split Stop/Delete and grant/revoke; require SUCCEEDED each.
  - Peer planning rows must distinguish apply vs execute.

Usage: pr304_r3_lifecycle_observe.py <token-file> <label>
  label: A|B
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
import time
import uuid

from mcp_testkit import LoopbackMCP
from pr304_r3_lifecycle_observe_lib import (
    PATH_PROOF_START,
    PATH_PROOF_STOP,
    SERVICE_BOXWEAVE,
    SERVICE_SCOPED,
    WINDOW_EXPECT_B,
    assert_lifecycle_matrix_complete,
    assert_operation_succeeded,
    assert_peer_planning_bundle,
    evaluate_window_ready,
    require_peer_planning_phases,
)
from pr304_r3_ready_observe_lib import (
    EXPECTED_PHASES_PER_PEER,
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
    SERVICE_BOXWEAVE: OUT / "observe-ready-boxweave.jsonl",
    SERVICE_SCOPED: OUT / "observe-ready-scoped.jsonl",
}
PREFIX = f"pr304-r3-life-{label.lower()}-"
KEY = f"pr304-r3-life-{label.lower()}-"
evidence: dict = {
    "label": label,
    "scope": "lifecycle_matrix_ready_windows",
    "ka_comment": "7830260712",
    "ops": {},
    "windows": {},
    "phases": [],
    "cleanup_residuals": [],
    "script_complete": False,
    "proved_ready_matrix": False,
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


def box_id_from_result(result: dict) -> str:
    box_id = result.get("box_id") or result.get("box_uuid")
    if not box_id:
        for res in result.get("resources", []) or []:
            if res.get("type") == "box":
                box_id = res.get("id")
                break
    if not box_id:
        raise AssertionError(f"create missing box: {result}")
    return str(box_id)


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

    def isolated_window(name: str, fn, *, path_proof: dict | None = None):
        """Serial isolated Ready window: validate per-row then evaluate expect."""
        if name not in WINDOW_EXPECT_B and label == "B":
            raise AssertionError(f"window {name!r} not in WINDOW_EXPECT_B")
        for path in LOGS.values():
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.is_file():
                path.write_text("", encoding="utf-8")
        # Snapshot log lengths so we only consider new lines; still use time
        # bounds for isolation and reject foreign-service mix-in in lib.
        t0 = time.time_ns()
        result = fn()
        t1 = time.time_ns()
        per_svc_rows = {svc: read_log(path) for svc, path in LOGS.items()}
        evaluated = evaluate_window_ready(
            window=name,
            label=label,
            per_service_rows=per_svc_rows,
            t0_ns=t0,
            t1_ns=t1,
            path_proof=path_proof,
        )
        record = {
            "t0_ns": t0,
            "t1_ns": t1,
            "result": result,
            **evaluated,
        }
        evidence["windows"][name] = record
        phase("window", window=name, verdict=evaluated.get("verdict"), ready=evaluated.get("ready_deltas"))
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
            result = assert_operation_succeeded(wait(oid, 300), op="create_a")
            boxes["a"] = box_id_from_result(result)
            wait(admit("box_wait_ready", "ready-a", box_id=boxes["a"]), 180)
            return {"box_id": boxes["a"], "operation_id": oid, "state": result.get("state")}

        isolated_window("create_a", create_a)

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
            result = assert_operation_succeeded(wait(oid, 300), op="create_b")
            boxes["b"] = box_id_from_result(result)
            wait(admit("box_wait_ready", "ready-b", box_id=boxes["b"]), 180)
            return {"box_id": boxes["b"], "operation_id": oid, "state": result.get("state")}

        isolated_window("create_b", create_b)

        def stop_a():
            oid = admit("box_stop", "stop-a", box_id=boxes["a"])
            result = assert_operation_succeeded(wait(oid, 180), op="stop_a")
            return {"operation_id": oid, "state": result.get("state")}

        isolated_window("stop_a", stop_a, path_proof=PATH_PROOF_STOP)

        def start_a():
            if "box_start" not in m.all_tools():
                raise AssertionError("box_start unavailable; cannot measure Start")
            oid = admit("box_start", "start-a", box_id=boxes["a"])
            result = assert_operation_succeeded(wait(oid, 180), op="start_a")
            wait(admit("box_wait_ready", "ready-a2", box_id=boxes["a"]), 180)
            return {"operation_id": oid, "state": result.get("state")}

        isolated_window("start_a", start_a, path_proof=PATH_PROOF_START)

        def peer_grant():
            grant_oid = admit(
                "box_peer_set",
                "grant",
                source_box_id=boxes["a"],
                target_box_id=boxes["b"],
                allow=True,
            )
            grant = assert_operation_succeeded(wait(grant_oid, 240), op="peer_grant")
            bound = wait_rows_for_originals(
                lambda: read_log(LOGS[SERVICE_SCOPED]),
                {"grant": grant_oid},
                expected_per=EXPECTED_PHASES_PER_PEER,
                timeout_s=45.0,
                poll_s=0.25,
            )
            phase_tags = require_peer_planning_phases(
                bound["grant"], label=label, tag="grant"
            )
            if label == "B":
                # Bundle needs both; grant-only delta check via assert_b path
                # in assert_peer_planning_bundle — use placeholder revoke later.
                from pr304_r3_ready_observe_lib import assert_b_planning_delta

                for i, row in enumerate(bound["grant"]):
                    assert_b_planning_delta(row.get("delta"), label=f"grant[{i}]")
                    if row.get("match_b") is not True:
                        raise AssertionError(f"grant[{i}] match_b want True")
            return {
                "operation_id": grant_oid,
                "state": grant.get("state"),
                "planning_rows": len(bound["grant"]),
                "planning_phases": phase_tags,
            }

        isolated_window("peer_grant", peer_grant)

        def peer_revoke():
            revoke_oid = admit(
                "box_peer_set",
                "revoke",
                source_box_id=boxes["a"],
                target_box_id=boxes["b"],
                allow=False,
            )
            revoke = assert_operation_succeeded(wait(revoke_oid, 240), op="peer_revoke")
            bound = wait_rows_for_originals(
                lambda: read_log(LOGS[SERVICE_SCOPED]),
                {"revoke": revoke_oid},
                expected_per=EXPECTED_PHASES_PER_PEER,
                timeout_s=45.0,
                poll_s=0.25,
            )
            phase_tags = require_peer_planning_phases(
                bound["revoke"], label=label, tag="revoke"
            )
            if label == "B":
                from pr304_r3_ready_observe_lib import assert_b_planning_delta

                for i, row in enumerate(bound["revoke"]):
                    assert_b_planning_delta(row.get("delta"), label=f"revoke[{i}]")
                    if row.get("match_b") is not True:
                        raise AssertionError(f"revoke[{i}] match_b want True")
            # Cross-check grant+revoke bundle when both windows recorded.
            grant_oid = ops.get("grant", {}).get("operation_id")
            if grant_oid:
                both = wait_rows_for_originals(
                    lambda: read_log(LOGS[SERVICE_SCOPED]),
                    {"grant": grant_oid, "revoke": revoke_oid},
                    expected_per=EXPECTED_PHASES_PER_PEER,
                    timeout_s=5.0,
                    poll_s=0.1,
                )
                if label in ("A", "B"):
                    evidence["peer_planning_bundle"] = assert_peer_planning_bundle(
                        label=label,
                        grant_rows=both["grant"],
                        revoke_rows=both["revoke"],
                    )
            return {
                "operation_id": revoke_oid,
                "state": revoke.get("state"),
                "planning_rows": len(bound["revoke"]),
                "planning_phases": phase_tags,
            }

        isolated_window("peer_revoke", peer_revoke)

        def stop_b():
            oid = admit("box_stop", "stop-b", box_id=boxes["b"])
            result = assert_operation_succeeded(wait(oid, 180), op="stop_b")
            return {"operation_id": oid, "state": result.get("state")}

        isolated_window("stop_b", stop_b, path_proof=PATH_PROOF_STOP)

        def delete_b():
            oid = admit("box_delete", "del-b", box_id=boxes["b"])
            result = assert_operation_succeeded(wait(oid, 180), op="delete_b")
            boxes.pop("b", None)
            return {"operation_id": oid, "state": result.get("state")}

        isolated_window("delete_b", delete_b)

        assert_lifecycle_matrix_complete(evidence["windows"], label=label)
        evidence["proved_ready_matrix"] = True
        evidence["script_complete"] = True
        phase("assert_ok", label=label, proved_ready_matrix=True)
    except Exception as exc:  # noqa: BLE001
        evidence["fatal_error"] = str(exc)
        evidence["script_complete"] = True
        evidence["proved_ready_matrix"] = False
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
# Distinguish script completion from proved Ready matrix (Ka 7830260712).
print(
    "KA_R3_LIFECYCLE_SCRIPT_COMPLETE label="
    + label
    + " proved="
    + str(bool(evidence.get("proved_ready_matrix"))),
    flush=True,
)
if evidence.get("fatal_error") or not evidence.get("proved_ready_matrix"):
    print("KA_R3_LIFECYCLE_OBSERVE_FAIL label=" + label, flush=True)
    sys.exit(1)
print("KA_R3_LIFECYCLE_OBSERVE_PASS label=" + label, flush=True)
sys.exit(0)
