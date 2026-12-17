#!/usr/bin/env python3
"""R2-P1.2 real-path B observe: MCP grant/revoke with N distinct members.

Requires root on an activated topology-lan-v1 product lab, private token,
mcp_testkit on PYTHONPATH, and boxweave.service running with:
  BOXWEAVE_PR304_LAN_OBSERVE_COUNTS=1
  BOXWEAVE_PR304_LAN_OBSERVE_LOG=<path>  (optional; default below)

Usage: pr304_r2p1_realpath_observe.py <token-file> <N>
Writes evidence under /root/pr304-ka-delivery/. Exits nonzero on unmet asserts.
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import subprocess
import sys
import time
import uuid

from mcp_testkit import LoopbackMCP, MCPToolError

assert os.geteuid() == 0
assert len(sys.argv) == 3
token_path = pathlib.Path(sys.argv[1])
n = int(sys.argv[2])
assert n in (2, 8), "N must be 2 or 8"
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

OUT = pathlib.Path("/root/pr304-ka-delivery")
OUT.mkdir(parents=True, exist_ok=True)
LOG = pathlib.Path(
    os.environ.get(
        "BOXWEAVE_PR304_LAN_OBSERVE_LOG",
        str(OUT / "observe-planning-realpath.jsonl"),
    )
)
PREFIX = "pr304-r2p1-obs-"
KEY = "pr304-r2p1-obs-"
evidence: dict = {
    "n": n,
    "policy": installed.get("identity"),
    "observe_log": str(LOG),
    "ops": {},
    "boxes": {},
    "phases": [],
    "observe_rows": [],
}


def phase(name: str, **fields):
    row = {"name": name, "ts": time.time(), **fields}
    evidence["phases"].append(row)
    print("KA_R2P1_OBS_PHASE=" + json.dumps(row, sort_keys=True, default=str), flush=True)


def predicted_b() -> dict:
    return {
        "ready_calls": 1,
        "workload_snapshots": 2,
        "host_snapshots": 2,
        "guard_readbacks": 1,
    }


def read_log_rows() -> list[dict]:
    if not LOG.is_file():
        return []
    rows = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def assert_b_delta(delta: dict, *, label: str) -> None:
    want = predicted_b()
    for k, w in want.items():
        got = int(delta.get(k, -1))
        if got != w:
            raise AssertionError(f"{label}: {k} got {got} want {w} delta={delta}")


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
                    work_ref="pr304/r2p1-obs",
                    agent_ref="pr304-r2-p1",
                ),
            ).structured
        except MCPToolError as exc:
            ops[suffix] = {"tool": tool, "admit_error": str(exc)}
            raise
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        ops[suffix] = {"tool": tool, "operation_id": oid}
        print("KA_R2P1_OBS_ORIGINAL=" + suffix + ":" + oid, flush=True)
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
        oid = admit(
            "box_peer_set",
            label,
            source_box_id=src,
            target_box_id=dst,
            allow=allow,
        )
        result = wait(oid, 240)
        row = {
            "state": result.get("state"),
            "error": result.get("error"),
            "error_class": result.get("error_class"),
            "operation_id": oid,
        }
        ops[label]["result"] = row
        if row["state"] != "SUCCEEDED":
            raise AssertionError(f"peer {label}: {row}")
        return row

    def product_stop_delete(box_id: str, label: str) -> None:
        stop = wait(admit("box_stop", label + "-stop", box_id=box_id), 180)
        if stop.get("state") not in ("SUCCEEDED", "FAILED"):
            raise AssertionError(f"stop {label}: {stop}")
        # Already stopped is acceptable for cleanup.
        dele = wait(admit("box_delete", label + "-del", box_id=box_id), 180)
        if dele.get("state") != "SUCCEEDED":
            raise AssertionError(f"delete {label}: {dele}")

    # Truncate observe log so rows correlate to this run only.
    if LOG.is_file():
        LOG.write_text("", encoding="utf-8")
    else:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.write_text("", encoding="utf-8")
    phase("observe_log_truncated", path=str(LOG))

    names = [PREFIX + f"n{n}-{i}" for i in range(n)]
    try:
        for i, name in enumerate(names):
            create_box(chr(ord("a") + i), name)
        phase("members_ready", n=n, box_ids=dict(boxes))

        before_rows = len(read_log_rows())
        grant = peer_transition("grant-ab", boxes["a"], boxes["b"], allow=True)
        time.sleep(0.5)
        rows = read_log_rows()
        phase(
            "after_grant",
            peer=grant,
            log_rows_before=before_rows,
            log_rows_after=len(rows),
        )
        grant_rows = [r for r in rows[before_rows:] if r.get("original_id") == grant["operation_id"]]
        # One Peer original may run multiple planning phases (apply + execute);
        # each successful B build must still be exactly 1/2/2/1.
        if len(grant_rows) < 1:
            raise AssertionError(
                f"grant observe rows for {grant['operation_id']}: got {len(grant_rows)} rows={rows[before_rows:]}"
            )
        for i, row in enumerate(grant_rows):
            assert_b_delta(row.get("delta") or {}, label=f"grant[{i}]")
            if row.get("match_b") is not True:
                raise AssertionError(f"grant[{i}] match_b want True got {row.get('match_b')}")
        evidence["observe_rows"].append(
            {"phase": "grant", "count": len(grant_rows), "rows": grant_rows}
        )

        before_revoke = len(read_log_rows())
        revoke = peer_transition("revoke-ab", boxes["a"], boxes["b"], allow=False)
        time.sleep(0.5)
        rows = read_log_rows()
        revoke_rows = [
            r for r in rows[before_revoke:] if r.get("original_id") == revoke["operation_id"]
        ]
        if len(revoke_rows) < 1:
            raise AssertionError(
                f"revoke observe rows for {revoke['operation_id']}: got {len(revoke_rows)}"
            )
        for i, row in enumerate(revoke_rows):
            assert_b_delta(row.get("delta") or {}, label=f"revoke[{i}]")
            if row.get("match_b") is not True:
                raise AssertionError(f"revoke[{i}] match_b want True got {row.get('match_b')}")
        evidence["observe_rows"].append(
            {"phase": "revoke", "count": len(revoke_rows), "rows": revoke_rows}
        )
        phase(
            "grant_revoke_observe_ok",
            n=n,
            predicted=predicted_b(),
            grant_phases=len(grant_rows),
            revoke_phases=len(revoke_rows),
        )
    except Exception as exc:  # noqa: BLE001
        evidence["fatal_error"] = str(exc)
        phase("fatal", error=str(exc))
    finally:
        # Cleanup: revoke if needed then stop/delete all created boxes.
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

path = OUT / f"r2p1-realpath-observe-n{n}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_R2P1_OBS_JSON=" + str(path), flush=True)
print(
    "KA_R2P1_OBS_SUMMARY="
    + json.dumps(
        {
            "n": n,
            "fatal_error": evidence.get("fatal_error"),
            "observe_rows": len(evidence.get("observe_rows") or []),
            "phases": len(evidence["phases"]),
        },
        sort_keys=True,
    ),
    flush=True,
)
if evidence.get("fatal_error"):
    print("KA_R2P1_REALPATH_OBSERVE_FAIL n=" + str(n), flush=True)
    sys.exit(1)
print("KA_R2P1_REALPATH_OBSERVE_PASS n=" + str(n), flush=True)
sys.exit(0)
