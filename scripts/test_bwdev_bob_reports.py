"""Offline report aggregation and conservative evidence handling."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import bob_reports


def index(head="a" * 40):
    return {"schema_version": 1, "profile": "smoke", "candidate": {"commit": head},
            "evidence_kind": "INSTALLED_LOCAL_MCP", "verdict": "PASS",
            "selected_cases": ["project-review-clean"], "elapsed_seconds": 3.5,
            "stages": [{"id": "cases", "verdict": "PASS", "tool_calls": 5,
                        "elapsed_seconds": 2.0}]}


class ReportTests(unittest.TestCase):
    def test_summary_does_not_infer_owner_actions_or_echo_other_fields(self):
        data = index()
        data["unrelated"] = "not a report field"
        result = bob_reports.summarize(data)
        self.assertEqual(result["reported_stage_tool_calls"], 5)
        self.assertEqual(result["recorded_verdict"], "PASS")
        self.assertIsNone(result["owner_shell_interventions"])
        self.assertNotIn("unrelated", result)

    def test_blocked_and_incomplete(self):
        data = index()
        data["verdict"] = "BLOCKED_UNKNOWN"
        data["stages"][0] = {"id": "cases", "verdict": "BLOCKED_UNKNOWN"}
        result = bob_reports.summarize(data)
        self.assertEqual(result["recorded_verdict"], "BLOCKED_UNKNOWN")
        self.assertIsNone(result["reported_stage_tool_calls"])
        data["verdict"] = "PASS"
        with self.assertRaises(ValueError):
            bob_reports.summarize(data)

    def test_busy_is_a_recorded_blocker(self):
        data = index()
        data["verdict"] = "BLOCKED_BUSY"
        data["stages"][0]["verdict"] = "BLOCKED_BUSY"
        result = bob_reports.summarize(data)
        self.assertEqual(result["recorded_verdict"], "BLOCKED_BUSY")
        self.assertEqual(result["stages"][0]["recorded_verdict"], "BLOCKED_BUSY")

    def test_conflicting_or_invalid_index(self):
        for change in ({"source_commit": "b" * 40}, {"schema_version": True},
                       {"elapsed_seconds": float("nan")}, {"stages": []},
                       {"selected_cases": ["a", "a"]}, {"verdict": "arbitrary"},
                       {"evidence_kind": "unknown"}):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    bob_reports.summarize(dict(index(), **change))

    def test_collect_and_missing_or_changed_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / name for name in ("a", "b"))
            for path, head in ((a, "a" * 40), (b, "b" * 40)):
                path.mkdir()
                (path / "index.json").write_text(json.dumps(index(head)), encoding="utf-8")
            result, complete = bob_reports.collect([a, b])
            self.assertTrue(complete)
            self.assertTrue(result["same_selection"])
            self.assertEqual(len(result["reports"]), 2)
            data = index()
            data["selected_cases"] = ["other"]
            (b / "index.json").write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(bob_reports.collect([a, b])[0]["same_selection"])
            (b / "index.json").unlink()
            result, complete = bob_reports.collect([a, b])
            self.assertFalse(complete)
            self.assertEqual(result["reports"][1]["error"], "REPORT_MISSING_OR_INVALID")

    def test_invalid_files_and_duplicate_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "index.json"
            path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                bob_reports.read_index(root)
            path.unlink()
            target = root / "other.json"
            target.write_text(json.dumps(index()), encoding="utf-8")
            path.symlink_to(target)
            with self.assertRaises(OSError):
                bob_reports.read_index(root)
            path.unlink()
            path.write_bytes(b"x" * (bob_reports.MAX_INDEX + 1))
            with self.assertRaises(ValueError):
                bob_reports.read_index(root)

    def test_cli_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.json").write_text(json.dumps(index()), encoding="utf-8")
            proc = subprocess.run([sys.executable, "-B", "dev/bwdev", "--json", "bob",
                                   "mcp-report", str(root)], cwd=ROOT, capture_output=True,
                                  text=True, check=True)
            data = json.loads(proc.stdout)
            self.assertFalse(data["installed_acceptance"])
            self.assertEqual(data["evidence_kind"], "OFFLINE_REPORT_REVIEW")
            self.assertEqual(data["reports"][0]["recorded_verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
