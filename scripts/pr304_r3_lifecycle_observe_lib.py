"""Pure helpers for R3 lifecycle Ready-window acceptance (Ka 7830260712).

Kept free of MCP so negative cases can be unit-tested without a lab.
"""
from __future__ import annotations

from typing import Any

from pr304_r3_ready_observe_lib import (
    EXPECTED_PHASES_PER_PEER,
    assert_peer_planning_bundle,
    require_int_delta,
)

# Services that emit Ready JSONL when observe env is enabled.
SERVICE_SCOPED = "scoped-lifecycle"
SERVICE_BOXWEAVE = "boxweave"

# B Ready-window keys that must be ints when a Ready row is present.
B_READY_KEYS = (
    "ready_calls",
    "owned_boundary",
    "workload_snapshots",
    "host_snapshots",
    "guard_readbacks",
    "global_projects",
    "global_networks",
    "global_instances",
)
GLOBAL_KEYS = ("global_projects", "global_networks", "global_instances")

# Peer planning phases that must both appear for one original_id on B.
PEER_PLANNING_PHASES = ("apply", "execute")

# Path proofs for mutations that intentionally do not enter Ready admission.
# Missing Ready rows may be marked N/A only when a proof is attached and the
# isolated serial window contains no foreign Ready rows.
PATH_PROOF_STOP = {
    "op": "box_stop",
    "product_path": "internal/control/box_tools.go:operateBoxPowerTimeout",
    "ready_callers": (),
    "note": (
        "box_stop uses power timeout only; lifecycle socket admits CREATE/DELETE; "
        "no nativeLANLifecycleReady / PlanningCapture on Stop."
    ),
    "source_refs": (
        "internal/control/box_tools.go",
        "internal/install/network_peer_scoped_lifecycle_socket.go",
    ),
}
PATH_PROOF_START = {
    "op": "box_start",
    "product_path": "internal/control/box_tools.go:operateBoxPower / box_start",
    "ready_callers": (),
    "note": (
        "box_start uses verified power start; does not call "
        "nativeLANLifecycleReady or scoped Peer planning capture."
    ),
    "source_refs": (
        "internal/control/box_tools.go",
        "internal/install/network_peer_scoped_lifecycle_socket.go",
    ),
}

# Per-operation Ready expectations for label B (observe-enabled lab).
# expected_services: must emit >=1 validated Ready row — missing ≠ PASS.
# na_with_path_proof: empty Ready is N/A only with path proof + clean window.
# boxweave is not expected: Ready admission runs in scoped-lifecycle (root).
WINDOW_EXPECT_B: dict[str, dict[str, Any]] = {
    "create_a": {
        "expected_services": (SERVICE_SCOPED,),
        "optional_services": (SERVICE_BOXWEAVE,),
        "na_with_path_proof": False,
    },
    "create_b": {
        "expected_services": (SERVICE_SCOPED,),
        "optional_services": (SERVICE_BOXWEAVE,),
        "na_with_path_proof": False,
    },
    "stop_a": {
        "expected_services": (),
        "optional_services": (SERVICE_BOXWEAVE, SERVICE_SCOPED),
        "na_with_path_proof": True,
        "path_proof": PATH_PROOF_STOP,
    },
    "start_a": {
        "expected_services": (),
        "optional_services": (SERVICE_BOXWEAVE, SERVICE_SCOPED),
        "na_with_path_proof": True,
        "path_proof": PATH_PROOF_START,
    },
    "peer_grant": {
        "expected_services": (SERVICE_SCOPED,),
        "optional_services": (SERVICE_BOXWEAVE,),
        "na_with_path_proof": False,
        "peer_phases": True,
    },
    "peer_revoke": {
        "expected_services": (SERVICE_SCOPED,),
        "optional_services": (SERVICE_BOXWEAVE,),
        "na_with_path_proof": False,
        "peer_phases": True,
    },
    "stop_b": {
        "expected_services": (),
        "optional_services": (SERVICE_BOXWEAVE, SERVICE_SCOPED),
        "na_with_path_proof": True,
        "path_proof": PATH_PROOF_STOP,
    },
    "delete_b": {
        "expected_services": (SERVICE_SCOPED,),
        "optional_services": (SERVICE_BOXWEAVE,),
        "na_with_path_proof": False,
    },
}


def validate_ready_row(row: Any, *, service: str, window: str) -> dict[str, int]:
    """Validate one Ready row before any summing. Returns int delta."""
    if not isinstance(row, dict):
        raise AssertionError(f"{window} {service}: ready row not an object")
    if row.get("kind") != "ready":
        raise AssertionError(f"{window} {service}: kind want ready got {row.get('kind')!r}")
    svc = row.get("service")
    if svc != service:
        raise AssertionError(
            f"{window}: ready row service={svc!r} want {service!r} (reject mix-in)"
        )
    ts = row.get("ts_unix_ns")
    if type(ts) is not int:
        raise AssertionError(f"{window} {service}: ts_unix_ns not int")
    delta = row.get("delta")
    if not isinstance(delta, dict):
        raise AssertionError(f"{window} {service}: delta missing or not object")
    out: dict[str, int] = {}
    for key in B_READY_KEYS:
        out[key] = require_int_delta(delta, key)
    return out


def sum_validated_ready_deltas(deltas: list[dict[str, int]]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for delta in deltas:
        for k, v in delta.items():
            totals[k] = totals.get(k, 0) + v
    return totals


def ready_rows_in_window(
    rows: list[dict],
    *,
    service: str,
    t0_ns: int,
    t1_ns: int,
    window: str,
) -> list[dict[str, int]]:
    """Collect per-row validated Ready deltas inside [t0_ns, t1_ns] for service.

    Rejects foreign-service Ready rows that fall inside the isolated window
    (mix-in). Non-ready kinds are ignored for the Ready sum but peer_planning
    is left for separate binding.
    """
    validated: list[dict[str, int]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise AssertionError(f"{window}: observe row is not an object")
        kind = row.get("kind")
        ts = row.get("ts_unix_ns")
        if type(ts) is not int or ts < t0_ns or ts > t1_ns:
            continue
        if kind == "ready":
            svc = row.get("service")
            if svc != service:
                raise AssertionError(
                    f"{window}: foreign ready service={svc!r} inside isolated "
                    f"window for {service} (reject mix-in)"
                )
            validated.append(validate_ready_row(row, service=service, window=window))
        elif kind not in (None, "peer_planning", "ready"):
            # Unknown kinds inside the window are recorded but do not fill Ready.
            continue
    return validated


def assert_zero_globals(totals: dict[str, int], *, window: str, service: str) -> None:
    for k in GLOBAL_KEYS:
        if k not in totals:
            raise AssertionError(f"{window} {service}: missing {k} after validate")
        if totals[k] != 0:
            raise AssertionError(f"{window} {service} {k}={totals[k]} want 0")


def evaluate_window_ready(
    *,
    window: str,
    label: str,
    per_service_rows: dict[str, list[dict]],
    t0_ns: int,
    t1_ns: int,
    path_proof: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one isolated Ready window. Missing expected evidence fails.

    Returns a structured verdict. Does not treat empty logs as measured zero.
    Script completion is separate from proved zero globals.
    """
    if label == "A":
        # Old A may lack B Ready keys / observe entirely — mark unmeasurable.
        return {
            "window": window,
            "label": "A",
            "verdict": "UNMEASURABLE",
            "reason": "A binary may omit B Ready observe keys; not treated as measured 0",
            "ready_deltas": {},
            "services": {},
        }

    expect = WINDOW_EXPECT_B.get(window)
    if expect is None:
        raise AssertionError(f"unknown window {window!r}; no Ready expectation")

    services_out: dict[str, Any] = {}
    ready_deltas: dict[str, dict[str, int]] = {}
    expected = tuple(expect["expected_services"])
    optional = tuple(expect.get("optional_services") or ())
    na_ok = bool(expect.get("na_with_path_proof"))

    for svc, rows in per_service_rows.items():
        deltas = ready_rows_in_window(
            rows, service=svc, t0_ns=t0_ns, t1_ns=t1_ns, window=window
        )
        if not deltas:
            services_out[svc] = {
                "ready_row_count": 0,
                "status": "absent",
            }
            continue
        totals = sum_validated_ready_deltas(deltas)
        assert_zero_globals(totals, window=window, service=svc)
        ready_deltas[svc] = totals
        services_out[svc] = {
            "ready_row_count": len(deltas),
            "status": "measured",
            "delta": totals,
        }

    missing_expected = [s for s in expected if services_out.get(s, {}).get("status") != "measured"]
    if missing_expected:
        if na_ok:
            raise AssertionError(
                f"{window}: expected services {missing_expected} absent but "
                f"na_with_path_proof windows must not list expected_services"
            )
        raise AssertionError(
            f"{window}: missing expected Ready evidence for {missing_expected}; "
            f"absent log is not PASS / not measured 0"
        )

    if not expected and na_ok:
        # Require path proof; empty Ready alone is not zero-call proof.
        proof = path_proof if path_proof is not None else expect.get("path_proof")
        if not isinstance(proof, dict) or not proof.get("product_path"):
            raise AssertionError(
                f"{window}: empty Ready requires path proof; missing log ≠ zero calls"
            )
        if proof.get("ready_callers") not in ((), [], None):
            raise AssertionError(f"{window}: path proof claims ready_callers nonempty")
        # Any measured Ready on optional services would contradict N/A path proof.
        measured_any = [s for s, v in services_out.items() if v.get("status") == "measured"]
        if measured_any:
            raise AssertionError(
                f"{window}: path proof says no Ready path but measured rows on {measured_any}"
            )
        for s in optional:
            services_out.setdefault(
                s,
                {"ready_row_count": 0, "status": "n/a_path_proven"},
            )
        return {
            "window": window,
            "label": label,
            "verdict": "N/A",
            "path_proof": proof,
            "ready_deltas": ready_deltas,
            "services": services_out,
            "note": "no Ready admission on product path; not proved zero globals via observe",
        }

    # Expected services measured: optional absent stays unmeasured (not 0).
    for s in optional:
        if s not in services_out or services_out[s].get("status") == "absent":
            services_out[s] = {
                "ready_row_count": 0,
                "status": "unmeasured",
                "note": "optional service emitted no Ready rows in window",
            }

    return {
        "window": window,
        "label": label,
        "verdict": "PASS",
        "ready_deltas": ready_deltas,
        "services": services_out,
        "proved_zero_globals_on": list(expected),
    }


def require_peer_planning_phases(rows: list[dict], *, label: str, tag: str) -> dict[str, Any]:
    """Require distinct apply + execute phases; duplicate phase ≠ missing phase."""
    if label == "A":
        # Pre-phase-tag A: cannot prove apply≠execute; mark unmeasurable.
        phases = [r.get("planning_phase") for r in rows if isinstance(r, dict)]
        if any(p in PEER_PLANNING_PHASES for p in phases):
            # Unexpected: A grew phase tags — still require both if any present.
            return _require_phases(rows, tag=tag)
        return {
            "tag": tag,
            "verdict": "UNMEASURABLE",
            "reason": "A observe rows lack planning_phase apply/execute tags",
            "row_count": len(rows),
        }
    return _require_phases(rows, tag=tag)


def _require_phases(rows: list[dict], *, tag: str) -> dict[str, Any]:
    if len(rows) != EXPECTED_PHASES_PER_PEER:
        raise AssertionError(
            f"{tag}: want {EXPECTED_PHASES_PER_PEER} planning rows got {len(rows)}"
        )
    seen: dict[str, int] = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise AssertionError(f"{tag}[{i}]: row not object")
        phase = row.get("planning_phase")
        if phase not in PEER_PLANNING_PHASES:
            raise AssertionError(
                f"{tag}[{i}]: planning_phase={phase!r} want one of {PEER_PLANNING_PHASES}"
            )
        seen[phase] = seen.get(phase, 0) + 1
    for phase in PEER_PLANNING_PHASES:
        count = seen.get(phase, 0)
        if count != 1:
            raise AssertionError(
                f"{tag}: planning_phase {phase!r} count={count} want 1 "
                f"(duplicate cannot replace missing)"
            )
    return {
        "tag": tag,
        "verdict": "PASS",
        "phases": sorted(seen.keys()),
        "row_count": len(rows),
    }


def assert_operation_succeeded(result: Any, *, op: str) -> dict:
    if not isinstance(result, dict):
        raise AssertionError(f"{op}: result not an object: {type(result).__name__}")
    state = result.get("state")
    if state != "SUCCEEDED":
        raise AssertionError(f"{op}: state={state!r} want SUCCEEDED")
    return result


def assert_lifecycle_matrix_complete(windows: dict[str, Any], *, label: str) -> None:
    """Refuse overall PASS unless every expected window has a non-fail verdict."""
    expected_names = set(WINDOW_EXPECT_B.keys())
    got = set(windows.keys())
    missing = expected_names - got
    if missing:
        raise AssertionError(f"lifecycle matrix missing windows: {sorted(missing)}")
    for name in sorted(expected_names):
        w = windows[name]
        if not isinstance(w, dict):
            raise AssertionError(f"{name}: window record not object")
        verdict = w.get("verdict")
        if label == "A":
            if verdict not in ("UNMEASURABLE", "PASS", "N/A"):
                raise AssertionError(f"{name}: A verdict {verdict!r} not acceptable")
            continue
        if verdict not in ("PASS", "N/A"):
            raise AssertionError(
                f"{name}: verdict={verdict!r} blocks lifecycle PASS "
                f"(script done ≠ proved Ready)"
            )


# Re-export peer bundle helper for harness convenience.
__all__ = [
    "B_READY_KEYS",
    "GLOBAL_KEYS",
    "PATH_PROOF_START",
    "PATH_PROOF_STOP",
    "PEER_PLANNING_PHASES",
    "SERVICE_BOXWEAVE",
    "SERVICE_SCOPED",
    "WINDOW_EXPECT_B",
    "assert_lifecycle_matrix_complete",
    "assert_operation_succeeded",
    "assert_peer_planning_bundle",
    "assert_zero_globals",
    "evaluate_window_ready",
    "ready_rows_in_window",
    "require_peer_planning_phases",
    "sum_validated_ready_deltas",
    "validate_ready_row",
]
