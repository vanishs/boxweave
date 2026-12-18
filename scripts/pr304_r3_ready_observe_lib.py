"""Pure helpers for R3 Ready / Peer-planning observe acceptance.

Kept free of MCP so negative cases can be unit-tested without a lab.
"""
from __future__ import annotations

import time
from typing import Any, Callable

# Sealed B Peer-planning prediction (R3-1). Keys must be present as ints.
B_PLANNING_KEYS = (
    "ready_calls",
    "owned_boundary",
    "workload_snapshots",
    "host_snapshots",
    "guard_readbacks",
    "global_projects",
    "global_networks",
    "global_instances",
)
B_PLANNING_WANT = {
    "ready_calls": 1,
    "owned_boundary": 1,
    "workload_snapshots": 0,
    "host_snapshots": 0,
    "guard_readbacks": 1,
    "global_projects": 0,
    "global_networks": 0,
    "global_instances": 0,
}
# A (pre-R3-1) may omit owned_boundary / global_* entirely.
A_LEGACY_KEYS = (
    "ready_calls",
    "workload_snapshots",
    "host_snapshots",
    "guard_readbacks",
)
# One Peer original records apply + execute planning phases.
EXPECTED_PHASES_PER_PEER = 2


def require_int_delta(delta: Any, key: str) -> int:
    if not isinstance(delta, dict):
        raise AssertionError(f"delta not an object: {type(delta).__name__}")
    if key not in delta:
        raise AssertionError(f"delta missing key {key!r}")
    val = delta[key]
    if type(val) is not int:
        raise AssertionError(f"delta[{key!r}] type {type(val).__name__} want int")
    if val < 0:
        raise AssertionError(f"delta[{key!r}] negative: {val}")
    return val


def classify_a_delta(delta: Any) -> dict[str, Any]:
    """Return measured ints and which B keys are unmeasurable on A format."""
    if not isinstance(delta, dict):
        raise AssertionError(f"A delta not an object: {type(delta).__name__}")
    measured: dict[str, int] = {}
    unmeasurable: list[str] = []
    for key in A_LEGACY_KEYS:
        measured[key] = require_int_delta(delta, key)
    for key in B_PLANNING_KEYS:
        if key in A_LEGACY_KEYS:
            continue
        if key not in delta:
            unmeasurable.append(key)
            continue
        # Present but not int → hard fail (corrupt), not "unmeasurable".
        measured[key] = require_int_delta(delta, key)
    return {"measured": measured, "unmeasurable": unmeasurable, "format": "a"}


def assert_b_planning_delta(delta: Any, *, label: str) -> None:
    for key, want in B_PLANNING_WANT.items():
        got = require_int_delta(delta, key)
        if got != want:
            raise AssertionError(f"{label} {key}: got {got} want {want}")


def rows_for_original(rows: list[dict], original_id: str) -> list[dict]:
    if not isinstance(original_id, str) or len(original_id) != 32:
        raise AssertionError(f"invalid original_id: {original_id!r}")
    out = []
    for row in rows:
        if not isinstance(row, dict):
            raise AssertionError("observe row is not an object")
        # Ignore Ready-window rows and unrelated concurrent originals.
        kind = row.get("kind")
        if kind not in (None, "peer_planning"):
            continue
        if row.get("original_id") == original_id:
            out.append(row)
    return out


def wait_rows_for_originals(
    read_rows: Callable[[], list[dict]],
    originals: dict[str, str],
    *,
    expected_per: int = EXPECTED_PHASES_PER_PEER,
    timeout_s: float = 30.0,
    poll_s: float = 0.2,
) -> dict[str, list[dict]]:
    """Wait until each named original_id has exactly expected_per rows.

    Ignores unrelated concurrent original_ids. Fails on timeout or surplus.
    """
    if expected_per < 1:
        raise AssertionError("expected_per must be >= 1")
    if not originals:
        raise AssertionError("no originals to wait for")
    deadline = time.monotonic() + timeout_s
    last: dict[str, list[dict]] = {name: [] for name in originals}
    while True:
        rows = read_rows()
        if not isinstance(rows, list):
            raise AssertionError("read_rows must return a list")
        got: dict[str, list[dict]] = {}
        for name, oid in originals.items():
            matched = rows_for_original(rows, oid)
            if len(matched) > expected_per:
                raise AssertionError(
                    f"{name} {oid}: got {len(matched)} rows want <={expected_per}"
                )
            got[name] = matched
        last = got
        if all(len(v) == expected_per for v in got.values()):
            return got
        if time.monotonic() >= deadline:
            detail = {k: len(v) for k, v in last.items()}
            raise AssertionError(
                f"timed out waiting observe rows want {expected_per} each: {detail}"
            )
        time.sleep(poll_s)


def assert_peer_planning_bundle(
    *,
    label: str,
    grant_rows: list[dict],
    revoke_rows: list[dict],
    expected_per: int = EXPECTED_PHASES_PER_PEER,
) -> dict[str, Any]:
    """Accept Peer planning evidence for A or B; refuse empty/partial PASS."""
    if not grant_rows or not revoke_rows:
        raise AssertionError(
            f"empty peer observe: grant={len(grant_rows)} revoke={len(revoke_rows)}"
        )
    if len(grant_rows) != expected_per or len(revoke_rows) != expected_per:
        raise AssertionError(
            f"incomplete peer phases: grant={len(grant_rows)} revoke={len(revoke_rows)} "
            f"want {expected_per} each"
        )
    summary: dict[str, Any] = {
        "label": label,
        "grant_phases": len(grant_rows),
        "revoke_phases": len(revoke_rows),
        "a_unmeasurable": [],
        "deltas": [],
    }
    for phase_name, phase_rows in (("grant", grant_rows), ("revoke", revoke_rows)):
        for i, row in enumerate(phase_rows):
            delta = row.get("delta")
            tag = f"{phase_name}[{i}]"
            if label == "B":
                assert_b_planning_delta(delta, label=tag)
                if row.get("match_b") is not True:
                    raise AssertionError(f"{tag} match_b want True got {row.get('match_b')!r}")
                summary["deltas"].append({"phase": tag, "delta": delta, "match_b": True})
            else:
                classified = classify_a_delta(delta)
                summary["a_unmeasurable"] = sorted(
                    set(summary["a_unmeasurable"]) | set(classified["unmeasurable"])
                )
                summary["deltas"].append(
                    {
                        "phase": tag,
                        "measured": classified["measured"],
                        "unmeasurable": classified["unmeasurable"],
                        "match_b": row.get("match_b"),
                    }
                )
    return summary
