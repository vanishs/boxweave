#!/usr/bin/env python3
"""Negative/positive cases for R3 lifecycle Ready-window acceptance (Ka 7830260712)."""
from __future__ import annotations

import unittest

from pr304_r3_lifecycle_observe_lib import (
    PATH_PROOF_STOP,
    SERVICE_BOXWEAVE,
    SERVICE_SCOPED,
    WINDOW_EXPECT_B,
    assert_lifecycle_matrix_complete,
    assert_operation_succeeded,
    evaluate_window_ready,
    ready_rows_in_window,
    require_peer_planning_phases,
    validate_ready_row,
)
from pr304_r3_ready_observe_lib import (
    B_PLANNING_WANT,
    assert_peer_planning_bundle,
)


def b_ready(**overrides):
    d = {
        "ready_calls": 1,
        "owned_boundary": 1,
        "workload_snapshots": 0,
        "host_snapshots": 0,
        "guard_readbacks": 1,
        "global_projects": 0,
        "global_networks": 0,
        "global_instances": 0,
    }
    d.update(overrides)
    return d


def ready_row(service: str, delta: dict, *, ts: int = 100):
    return {
        "kind": "ready",
        "service": service,
        "ts_unix_ns": ts,
        "delta": delta,
        "match_b": True,
    }


def planning_row(oid: str, phase: str, delta: dict | None = None):
    return {
        "kind": "peer_planning",
        "original_id": oid,
        "planning_phase": phase,
        "delta": delta or dict(B_PLANNING_WANT),
        "match_b": True,
    }


GRANT = "a" * 32
REVOKE = "b" * 32


class ValidateReadyRowTests(unittest.TestCase):
    def test_missing_key_fails_before_sum(self):
        bad = b_ready()
        del bad["global_networks"]
        with self.assertRaisesRegex(AssertionError, "missing key"):
            validate_ready_row(
                ready_row(SERVICE_SCOPED, bad),
                service=SERVICE_SCOPED,
                window="create_a",
            )

    def test_wrong_service_rejected(self):
        with self.assertRaisesRegex(AssertionError, "service="):
            validate_ready_row(
                ready_row(SERVICE_BOXWEAVE, b_ready()),
                service=SERVICE_SCOPED,
                window="create_a",
            )


class WindowEvaluateTests(unittest.TestCase):
    def test_missing_expected_ready_cannot_pass(self):
        with self.assertRaisesRegex(AssertionError, "missing expected Ready"):
            evaluate_window_ready(
                window="create_a",
                label="B",
                per_service_rows={
                    SERVICE_SCOPED: [],
                    SERVICE_BOXWEAVE: [],
                },
                t0_ns=0,
                t1_ns=1000,
            )

    def test_partial_row_missing_key_cannot_pass(self):
        bad = b_ready()
        del bad["owned_boundary"]
        rows = [ready_row(SERVICE_SCOPED, bad, ts=50)]
        with self.assertRaisesRegex(AssertionError, "missing key"):
            evaluate_window_ready(
                window="create_a",
                label="B",
                per_service_rows={SERVICE_SCOPED: rows, SERVICE_BOXWEAVE: []},
                t0_ns=0,
                t1_ns=100,
            )

    def test_mixin_foreign_service_in_window_fails(self):
        rows = [
            ready_row(SERVICE_SCOPED, b_ready(), ts=50),
            ready_row(SERVICE_BOXWEAVE, b_ready(), ts=60),  # wrong tag in scoped log
        ]
        with self.assertRaisesRegex(AssertionError, "foreign ready|service="):
            ready_rows_in_window(
                rows,
                service=SERVICE_SCOPED,
                t0_ns=0,
                t1_ns=100,
                window="create_a",
            )

    def test_stop_empty_without_path_proof_fails(self):
        with self.assertRaisesRegex(AssertionError, "path proof"):
            evaluate_window_ready(
                window="stop_a",
                label="B",
                per_service_rows={SERVICE_SCOPED: [], SERVICE_BOXWEAVE: []},
                t0_ns=0,
                t1_ns=100,
                path_proof={"op": "box_stop"},  # missing product_path
            )

    def test_stop_empty_with_path_proof_is_na(self):
        # Force path_proof arg; WINDOW_EXPECT already has proof — pass explicitly.
        got = evaluate_window_ready(
            window="stop_a",
            label="B",
            per_service_rows={SERVICE_SCOPED: [], SERVICE_BOXWEAVE: []},
            t0_ns=0,
            t1_ns=100,
            path_proof=PATH_PROOF_STOP,
        )
        self.assertEqual(got["verdict"], "N/A")
        self.assertEqual(got["path_proof"]["op"], "box_stop")

    def test_stop_with_unexpected_ready_contradicts_path_proof(self):
        rows = [ready_row(SERVICE_SCOPED, b_ready(), ts=50)]
        with self.assertRaisesRegex(AssertionError, "path proof says no Ready"):
            evaluate_window_ready(
                window="stop_a",
                label="B",
                per_service_rows={SERVICE_SCOPED: rows, SERVICE_BOXWEAVE: []},
                t0_ns=0,
                t1_ns=100,
                path_proof=PATH_PROOF_STOP,
            )

    def test_create_measured_pass_zero_globals(self):
        rows = [
            ready_row(SERVICE_SCOPED, b_ready(), ts=10),
            ready_row(SERVICE_SCOPED, b_ready(ready_calls=2, owned_boundary=2, guard_readbacks=2), ts=20),
        ]
        got = evaluate_window_ready(
            window="create_a",
            label="B",
            per_service_rows={SERVICE_SCOPED: rows, SERVICE_BOXWEAVE: []},
            t0_ns=0,
            t1_ns=100,
        )
        self.assertEqual(got["verdict"], "PASS")
        self.assertEqual(got["ready_deltas"][SERVICE_SCOPED]["ready_calls"], 3)
        self.assertEqual(got["services"][SERVICE_BOXWEAVE]["status"], "unmeasured")

    def test_nonzero_global_fails(self):
        rows = [ready_row(SERVICE_SCOPED, b_ready(global_projects=1), ts=10)]
        with self.assertRaisesRegex(AssertionError, "global_projects"):
            evaluate_window_ready(
                window="create_a",
                label="B",
                per_service_rows={SERVICE_SCOPED: rows, SERVICE_BOXWEAVE: []},
                t0_ns=0,
                t1_ns=100,
            )

    def test_a_label_unmeasurable(self):
        got = evaluate_window_ready(
            window="create_a",
            label="A",
            per_service_rows={SERVICE_SCOPED: [], SERVICE_BOXWEAVE: []},
            t0_ns=0,
            t1_ns=100,
        )
        self.assertEqual(got["verdict"], "UNMEASURABLE")


class PeerPhaseTests(unittest.TestCase):
    def test_duplicate_apply_cannot_replace_execute(self):
        rows = [
            planning_row(GRANT, "apply"),
            planning_row(GRANT, "apply"),
        ]
        with self.assertRaisesRegex(AssertionError, "duplicate cannot replace missing"):
            require_peer_planning_phases(rows, label="B", tag="grant")

    def test_missing_phase_fails(self):
        rows = [planning_row(GRANT, "apply")]
        with self.assertRaisesRegex(AssertionError, "want 2"):
            require_peer_planning_phases(rows, label="B", tag="grant")

    def test_apply_execute_pass(self):
        rows = [
            planning_row(GRANT, "apply"),
            planning_row(GRANT, "execute"),
        ]
        got = require_peer_planning_phases(rows, label="B", tag="grant")
        self.assertEqual(got["verdict"], "PASS")

    def test_bundle_rejects_duplicate_phase(self):
        grant = [
            planning_row(GRANT, "apply"),
            planning_row(GRANT, "apply"),
        ]
        revoke = [
            planning_row(REVOKE, "apply"),
            planning_row(REVOKE, "execute"),
        ]
        with self.assertRaisesRegex(AssertionError, "duplicate cannot replace missing"):
            assert_peer_planning_bundle(label="B", grant_rows=grant, revoke_rows=revoke)

    def test_bundle_b_with_phases_pass(self):
        grant = [
            planning_row(GRANT, "apply"),
            planning_row(GRANT, "execute"),
        ]
        revoke = [
            planning_row(REVOKE, "apply"),
            planning_row(REVOKE, "execute"),
        ]
        summary = assert_peer_planning_bundle(
            label="B", grant_rows=grant, revoke_rows=revoke
        )
        self.assertEqual(summary["planning_phase_tags"]["grant"]["verdict"], "PASS")


class OperationSucceededTests(unittest.TestCase):
    def test_stop_failure_rejected(self):
        with self.assertRaisesRegex(AssertionError, "SUCCEEDED"):
            assert_operation_succeeded({"state": "FAILED"}, op="stop_a")

    def test_succeeded_ok(self):
        assert_operation_succeeded({"state": "SUCCEEDED"}, op="stop_a")


class MatrixCompleteTests(unittest.TestCase):
    def test_missing_window_blocks_pass(self):
        with self.assertRaisesRegex(AssertionError, "missing windows"):
            assert_lifecycle_matrix_complete({"create_a": {"verdict": "PASS"}}, label="B")

    def test_fail_verdict_blocks(self):
        windows = {name: {"verdict": "PASS"} for name in WINDOW_EXPECT_B}
        windows["stop_a"] = {"verdict": "FAIL"}
        with self.assertRaisesRegex(AssertionError, "blocks lifecycle PASS"):
            assert_lifecycle_matrix_complete(windows, label="B")


if __name__ == "__main__":
    unittest.main()
