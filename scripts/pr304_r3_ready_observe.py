#!/usr/bin/env python3
"""R3 Peer-planning Ready observation on an activated lab.

Requires root, BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1 on scoped-lifecycle
(Peer apply/execute planning runs there), topology-lan-v1 Ready, and
mcp_testkit on PYTHONPATH. The observe log must be the scoped-lifecycle
JSONL (see pr304_r3_ready_observe.sh).

Usage: pr304_r3_ready_observe.py <token-file> <label>
  label: A|B

Creates two Boxes, runs one Peer grant+revoke, waits for observe rows bound
to each original_id (apply+execute phases), and asserts:

  B — every B planning key present as int; matches sealed prediction;
      match_b true. Empty/partial/missing-field evidence cannot PASS.
  A — legacy keys measured; owned_boundary/global_* absent → unmeasurable
      (not treated as measured 0).

This is Peer-planning evidence only — not Create/Start/Stop/Delete matrix.
Cleanup residuals are reported separately and do not rewrite a PASS.
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import sys
import uuid

from mcp_testkit import LoopbackMCP, MCPToolError
from pr304_r3_ready_observe_lib import (
    EXPECTED_PHASES_PER_PEER,
    assert_peer_planning_bundle,
    wait_rows_for_originals,
)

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
        # Default matches shell: Peer planning is emitted by scoped-lifecycle.
        str(OUT / "observe-ready-scoped.jsonl"),
    )
)
PREFIX = f"pr304-r3-{label.lower()}-"
KEY = f"pr304-r3-{label.lower()}-"
evidence: dict = {
    "label": label,
    "scope": "peer_planning_ready_observe",
    "policy": installed.get("identity"),
    "inventory_sealed": bool(installed.get("inventory_sealed")),
    "observe_log": str(OBS_LOG),
    "expected_phases_per_peer": EXPECTED_PHASES_PER_PEER,
    "ops": {},
    "boxes": {},
    "phases": [],
    "cleanup_residuals": [],
}


def phase(name: str, **fields):
    row = {"name": name, "ts": __import__("time").time(), **fields}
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
        grant = peer("grant", boxes["a"], boxes["b"], allow=True)
        revoke = peer("revoke", boxes["a"], boxes["b"], allow=False)
        phase(
            "peer_ops_done",
            grant=grant,
            revoke=revoke,
            expected_phases_per_peer=EXPECTED_PHASES_PER_PEER,
        )
        bound = wait_rows_for_originals(
            read_log_rows,
            {"grant": grant["operation_id"], "revoke": revoke["operation_id"]},
            expected_per=EXPECTED_PHASES_PER_PEER,
            timeout_s=45.0,
            poll_s=0.25,
        )
        evidence["observe_rows"] = {
            "grant": bound["grant"],
            "revoke": bound["revoke"],
        }
        summary = assert_peer_planning_bundle(
            label=label,
            grant_rows=bound["grant"],
            revoke_rows=bound["revoke"],
        )
        evidence["planning_summary"] = summary
        evidence["deltas"] = summary.get("deltas")
        phase("assert_ok", label=label, summary=summary)
    except Exception as exc:  # noqa: BLE001
        evidence["fatal_error"] = str(exc)
        phase("fatal", error=str(exc))
    finally:
        if boxes.get("a") and boxes.get("b"):
            try:
                peer("cleanup-revoke", boxes["a"], boxes["b"], allow=False)
            except Exception as exc:  # noqa: BLE001
                residual = {"kind": "cleanup_revoke", "error": str(exc)}
                evidence["cleanup_residuals"].append(residual)
                phase("cleanup_residual", **residual)
        for lb, bid in list(boxes.items()):
            try:
                wait(admit("box_stop", "stop-" + lb, box_id=bid), 180)
                wait(admit("box_delete", "del-" + lb, box_id=bid), 180)
            except Exception as exc:  # noqa: BLE001
                residual = {"kind": "cleanup_box", "label": lb, "error": str(exc)}
                evidence["cleanup_residuals"].append(residual)
                phase("cleanup_residual", **residual)

path = OUT / f"r3-ready-observe-{label}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_R3_OBS_JSON=" + str(path), flush=True)
if evidence.get("cleanup_residuals"):
    print(
        "KA_R3_READY_OBSERVE_CLEANUP_RESIDUAL count="
        + str(len(evidence["cleanup_residuals"])),
        flush=True,
    )
if evidence.get("fatal_error"):
    print("KA_R3_READY_OBSERVE_FAIL label=" + label, flush=True)
    sys.exit(1)
print("KA_R3_READY_OBSERVE_PEER_PLANNING_PASS label=" + label, flush=True)
print("KA_R3_READY_OBSERVE_PASS label=" + label, flush=True)
sys.exit(0)
