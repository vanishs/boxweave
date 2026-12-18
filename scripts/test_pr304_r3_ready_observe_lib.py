#!/usr/bin/env python3
"""Negative and positive cases for R3 Ready observe acceptance helpers."""
from __future__ import annotations

import unittest

from pr304_r3_ready_observe_lib import (
    B_PLANNING_WANT,
    EXPECTED_PHASES_PER_PEER,
    assert_b_planning_delta,
    assert_peer_planning_bundle,
    classify_a_delta,
    require_int_delta,
    rows_for_original,
    wait_rows_for_originals,
)


def b_delta(**overrides):
    d = dict(B_PLANNING_WANT)
    d.update(overrides)
    return d


def row(
    oid: str,
    delta: dict,
    *,
    match_b: bool | None = True,
    planning_phase: str | None = None,
):
    out = {"original_id": oid, "delta": delta}
    if match_b is not None:
        out["match_b"] = match_b
    if planning_phase is not None:
        out["planning_phase"] = planning_phase
    return out


def b_phase_rows(oid: str):
    return [
        row(oid, b_delta(), planning_phase="apply"),
        row(oid, b_delta(), planning_phase="execute"),
    ]


GRANT = "a" * 32
REVOKE = "b" * 32
OTHER = "c" * 32


class RequireIntDeltaTests(unittest.TestCase):
    def test_missing_key_fails(self):
        with self.assertRaisesRegex(AssertionError, "missing key"):
            require_int_delta({"ready_calls": 1}, "owned_boundary")

    def test_default_zero_not_used(self):
        # Explicit: missing must not be treated as measured 0.
        with self.assertRaises(AssertionError):
            require_int_delta({}, "global_projects")

    def test_wrong_type_fails(self):
        with self.assertRaisesRegex(AssertionError, "want int"):
            require_int_delta({"owned_boundary": "1"}, "owned_boundary")


class ClassifyATests(unittest.TestCase):
    def test_legacy_a_marks_b_keys_unmeasurable(self):
        delta = {
            "ready_calls": 1,
            "workload_snapshots": 1,
            "host_snapshots": 0,
            "guard_readbacks": 1,
        }
        got = classify_a_delta(delta)
        self.assertEqual(got["measured"]["ready_calls"], 1)
        self.assertIn("owned_boundary", got["unmeasurable"])
        self.assertIn("global_projects", got["unmeasurable"])

    def test_a_corrupt_type_fails(self):
        delta = {
            "ready_calls": 1,
            "workload_snapshots": 1,
            "host_snapshots": 0,
            "guard_readbacks": 1,
            "owned_boundary": "x",
        }
        with self.assertRaisesRegex(AssertionError, "want int"):
            classify_a_delta(delta)


class BundleNegativeTests(unittest.TestCase):
    def test_empty_rows_cannot_pass(self):
        with self.assertRaisesRegex(AssertionError, "empty peer observe"):
            assert_peer_planning_bundle(label="B", grant_rows=[], revoke_rows=[])

    def test_only_grant_cannot_pass(self):
        grant = b_phase_rows(GRANT)
        with self.assertRaisesRegex(AssertionError, "empty peer observe"):
            assert_peer_planning_bundle(label="B", grant_rows=grant, revoke_rows=[])

    def test_partial_phases_cannot_pass(self):
        grant = [row(GRANT, b_delta(), planning_phase="apply")]  # only one of two
        revoke = b_phase_rows(REVOKE)
        with self.assertRaisesRegex(AssertionError, "incomplete peer phases"):
            assert_peer_planning_bundle(label="B", grant_rows=grant, revoke_rows=revoke)

    def test_missing_b_field_cannot_pass(self):
        bad = dict(B_PLANNING_WANT)
        del bad["global_networks"]
        grant = [
            row(GRANT, bad, planning_phase="apply"),
            row(GRANT, bad, planning_phase="execute"),
        ]
        revoke = b_phase_rows(REVOKE)
        with self.assertRaisesRegex(AssertionError, "missing key"):
            assert_peer_planning_bundle(label="B", grant_rows=grant, revoke_rows=revoke)

    def test_nonzero_global_cannot_pass(self):
        grant = [
            row(GRANT, b_delta(global_projects=1), planning_phase="apply"),
            row(GRANT, b_delta(), planning_phase="execute"),
        ]
        revoke = b_phase_rows(REVOKE)
        with self.assertRaisesRegex(AssertionError, "global_projects"):
            assert_peer_planning_bundle(label="B", grant_rows=grant, revoke_rows=revoke)

    def test_b_match_b_false_cannot_pass(self):
        grant = [
            row(GRANT, b_delta(), match_b=False, planning_phase="apply"),
            row(GRANT, b_delta(), planning_phase="execute"),
        ]
        revoke = b_phase_rows(REVOKE)
        with self.assertRaisesRegex(AssertionError, "match_b"):
            assert_peer_planning_bundle(label="B", grant_rows=grant, revoke_rows=revoke)

    def test_duplicate_phase_cannot_pass(self):
        grant = [
            row(GRANT, b_delta(), planning_phase="apply"),
            row(GRANT, b_delta(), planning_phase="apply"),
        ]
        revoke = b_phase_rows(REVOKE)
        with self.assertRaisesRegex(AssertionError, "duplicate cannot replace missing"):
            assert_peer_planning_bundle(label="B", grant_rows=grant, revoke_rows=revoke)


class BundlePositiveTests(unittest.TestCase):
    def test_b_full_bundle_passes(self):
        grant = b_phase_rows(GRANT)
        revoke = b_phase_rows(REVOKE)
        summary = assert_peer_planning_bundle(
            label="B", grant_rows=grant, revoke_rows=revoke
        )
        self.assertEqual(summary["grant_phases"], EXPECTED_PHASES_PER_PEER)
        self.assertEqual(summary["revoke_phases"], EXPECTED_PHASES_PER_PEER)

    def test_a_legacy_records_unmeasurable(self):
        a_delta = {
            "ready_calls": 1,
            "workload_snapshots": 1,
            "host_snapshots": 0,
            "guard_readbacks": 1,
        }
        grant = [row(GRANT, a_delta, match_b=False), row(GRANT, a_delta, match_b=False)]
        revoke = [row(REVOKE, a_delta, match_b=False), row(REVOKE, a_delta, match_b=False)]
        summary = assert_peer_planning_bundle(
            label="A", grant_rows=grant, revoke_rows=revoke
        )
        self.assertIn("owned_boundary", summary["a_unmeasurable"])
        self.assertIn("global_instances", summary["a_unmeasurable"])
        self.assertEqual(
            summary["planning_phase_tags"]["grant"]["verdict"], "UNMEASURABLE"
        )


class WaitOriginalTests(unittest.TestCase):
    def test_ignores_unrelated_concurrent_original(self):
        rows = [
            row(OTHER, b_delta()),
            row(GRANT, b_delta(), planning_phase="apply"),
            row(GRANT, b_delta(), planning_phase="execute"),
            row(REVOKE, b_delta(), planning_phase="apply"),
            row(REVOKE, b_delta(), planning_phase="execute"),
            row(OTHER, b_delta()),
        ]
        got = wait_rows_for_originals(
            lambda: rows,
            {"grant": GRANT, "revoke": REVOKE},
            timeout_s=0.5,
            poll_s=0.01,
        )
        self.assertEqual(len(got["grant"]), 2)
        self.assertEqual(len(got["revoke"]), 2)

    def test_timeout_when_empty(self):
        with self.assertRaisesRegex(AssertionError, "timed out"):
            wait_rows_for_originals(
                lambda: [],
                {"grant": GRANT, "revoke": REVOKE},
                timeout_s=0.15,
                poll_s=0.05,
            )

    def test_rows_for_original_filters(self):
        rows = [row(GRANT, b_delta()), row(OTHER, b_delta())]
        self.assertEqual(len(rows_for_original(rows, GRANT)), 1)

    def test_assert_b_rejects_missing_owned_boundary(self):
        d = dict(B_PLANNING_WANT)
        del d["owned_boundary"]
        with self.assertRaisesRegex(AssertionError, "missing key"):
            assert_b_planning_delta(d, label="x")


if __name__ == "__main__":
    unittest.main()
