"""Offline regressions for fail-closed matrix and CI schedule classifiers."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from bob_ci_schedule import classify as classify_ci
from bob_lab_harness import classify_matrix, classify_row

ROOT = Path(__file__).resolve().parents[1]


class HarnessTests(unittest.TestCase):
    def test_empty_sample_and_missing_counter_cannot_pass(self):
        empty = classify_row({
            "name": "ready-observe",
            "kind": "observe",
            "claimed": "PASS",
            "sample_count": 0,
            "required_counters": ["global_reads"],
            "counters": {},
        })
        self.assertEqual(empty["verdict"], "OPEN")
        self.assertIn("empty_sample", empty["gaps"])
        self.assertIn("missing_counter:global_reads", empty["gaps"])
        self.assertIn("claimed_pass", empty["gaps"])
        missing = classify_row({
            "name": "ready-observe",
            "kind": "observe",
            "claimed": "PASS",
            "sample_count": 2,
            "required_counters": ["global_reads"],
            "counters": {"global_reads": None},
        })
        self.assertEqual(missing["verdict"], "OPEN")
        self.assertIn("missing_counter:global_reads", missing["gaps"])

    def test_unknown_and_mcp_error_are_not_refuse_pass(self):
        unknown = classify_row({
            "name": "create-refuse",
            "kind": "expected_refuse",
            "claimed": "PASS",
            "sample_count": 1,
            "operation_state": "UNKNOWN",
            "attributed": True,
        })
        self.assertEqual(unknown["verdict"], "OPEN")
        self.assertIn("unknown_is_not_refuse", unknown["gaps"])
        error = classify_row({
            "name": "create-refuse",
            "kind": "expected_refuse",
            "claimed": "PASS",
            "sample_count": 1,
            "operation_state": "FAILED",
            "mcp_error": "MCPToolError",
            "attributed": True,
        })
        self.assertEqual(error["verdict"], "OPEN")
        self.assertIn("mcp_error", error["gaps"])
        succeeded = classify_row({
            "name": "create-refuse",
            "kind": "expected_refuse",
            "claimed": "PASS",
            "sample_count": 1,
            "operation_state": "SUCCEEDED",
            "attributed": True,
        })
        self.assertEqual(succeeded["verdict"], "OPEN")
        self.assertIn("refuse_requires_failed", succeeded["gaps"])

    def test_table_name_and_start_success_leave_isolation_open(self):
        table_only = classify_row({
            "name": "start-isolation",
            "kind": "isolation",
            "claimed": "PASS",
            "sample_count": 1,
            "operation_state": "SUCCEEDED",
            "nft_tables_present": True,
            "traffic": {"pass": False, "packet_count": 0},
        })
        self.assertEqual(table_only["verdict"], "OPEN")
        self.assertIn("table_name_is_not_isolation", table_only["gaps"])
        self.assertIn("isolation_open", table_only["gaps"])
        stamped = classify_row({
            "name": "start-isolation",
            "kind": "isolation",
            "claimed": "PASS",
            "sample_count": 1,
            "operation_state": "SUCCEEDED",
            "nft_tables_present": True,
            "traffic": {"pass": True, "packet_count": 4},
        })
        self.assertEqual(stamped["verdict"], "OPEN")
        self.assertIn("isolation_requires_deny_probe", stamped["gaps"])
        proved = classify_row({
            "name": "start-isolation",
            "kind": "isolation",
            "sample_count": 1,
            "operation_state": "SUCCEEDED",
            "nft_tables_present": True,
            "traffic": {
                "expected": "deny",
                "observed": "dropped",
                "packet_count": 4,
            },
        })
        self.assertEqual(proved["verdict"], "PASS")
        broken = classify_row({
            "name": "start-isolation",
            "kind": "isolation",
            "claimed": "PASS",
            "sample_count": 1,
            "traffic": {
                "expected": "deny",
                "observed": "delivered",
                "packet_count": 4,
            },
        })
        self.assertEqual(broken["verdict"], "FAIL")
        self.assertIn("isolation_broken", broken["gaps"])

    def test_empty_matrix_and_open_row_cannot_claim_pass(self):
        empty = classify_matrix({"rows": [], "claimed": "PASS"})
        self.assertEqual(empty["verdict"], "OPEN")
        self.assertIn("empty_matrix", empty["gaps"])
        mixed = classify_matrix({
            "claimed": "PASS",
            "rows": [
                {
                    "name": "delivery",
                    "kind": "success",
                    "sample_count": 1,
                    "operation_state": "SUCCEEDED",
                    "guest_exit": 0,
                },
                {
                    "name": "start-isolation",
                    "kind": "isolation",
                    "sample_count": 1,
                    "operation_state": "SUCCEEDED",
                    "nft_tables_present": True,
                },
            ],
        })
        self.assertEqual(mixed["verdict"], "OPEN")
        self.assertIn("claimed_pass", mixed["gaps"])
        self.assertFalse(mixed["recover"])

    def test_cli_rejects_relative_matrix(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/bob_lab_harness.py"),
             "--matrix", "relative.json"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("canonical absolute path required", proc.stderr)


class CiScheduleTests(unittest.TestCase):
    def test_stacked_base_empty_checks_are_not_scheduled(self):
        result = classify_ci({
            "base": "fix/topic-stack",
            "head": "a" * 40,
            "check_runs_total": 0,
            "workflow_runs_total": 0,
            "combined_state": "pending",
        })
        self.assertEqual(result["verdict"], "NOT_SCHEDULED")
        self.assertFalse(result["wait"])
        self.assertFalse(result["pass"])

    def test_required_base_empty_checks_are_not_yet_visible(self):
        result = classify_ci({
            "base": "v1",
            "check_runs_total": 0,
            "workflow_runs_total": 0,
            "combined_state": "pending",
        })
        self.assertEqual(result["verdict"], "NOT_YET_VISIBLE")
        self.assertTrue(result["wait"])
        self.assertFalse(result["pass"])

    def test_failed_and_pending_are_distinct(self):
        failed = classify_ci({
            "base": "v1",
            "check_runs_total": 3,
            "failed_count": 1,
            "combined_state": "failure",
        })
        self.assertEqual(failed["verdict"], "FAIL")
        pending = classify_ci({
            "base": "v1",
            "check_runs_total": 3,
            "pending_count": 2,
            "combined_state": "pending",
        })
        self.assertEqual(pending["verdict"], "PENDING")
        success = classify_ci({
            "base": "v1",
            "check_runs_total": 3,
            "combined_state": "success",
        })
        self.assertEqual(success["verdict"], "OBSERVED_SUCCESS")
        self.assertFalse(success["pass"])
        cancelled = classify_ci({
            "base": "v1",
            "check_runs_total": 3,
            "cancelled_count": 1,
            "combined_state": "pending",
        })
        self.assertEqual(cancelled["verdict"], "PENDING")
        superseded = classify_ci({
            "base": "v1",
            "check_runs_total": 3,
            "cancelled_count": 2,
            "combined_state": "missing",
        })
        self.assertEqual(superseded["verdict"], "CANCELLED")
        self.assertFalse(superseded["pass"])

    def test_cli_classifies_saved_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checks.json"
            path.write_text(json.dumps({
                "base": "cursor/stack-parent",
                "check_runs_total": 0,
                "workflow_runs_total": 0,
                "combined_state": "pending",
            }), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/bob_ci_schedule.py"),
                 "--observation", str(path.resolve())],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["verdict"], "NOT_SCHEDULED")


if __name__ == "__main__":
    unittest.main()
