"""Compact journal projection uses recorded evidence only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mcp_suite_batch import inspect_journal


class CompactTests(unittest.TestCase):
    def test_counts_and_review_without_raw_intents(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.jsonl"
            events = [
                {"event": "start", "run_id": "test-run", "suite": "case"},
                {"event": "intent", "step": "create", "tool": "box_create",
                 "mutation": True, "idempotency_key": "not-for-compact-output"},
                {"event": "receipt", "step": "create", "operation_id": "a"*32},
                {"event": "observation", "step": "create", "operation_id": "a"*32,
                 "state": "UNKNOWN"},
                {"event": "step", "step": "create", "verdict": "BLOCKED_UNKNOWN",
                 "diagnostic": {"code": "UNKNOWN_BLOCKER", "extra": "not-for-output"}},
                {"event": "finish", "verdict": "BLOCKED_UNKNOWN", "tool_calls": 3},
            ]
            path.write_text("".join(json.dumps(e)+"\n" for e in events))
            summary = inspect_journal(path, compact=True)
            self.assertEqual(summary["intent_counts"], {"box_create": 1})
            self.assertEqual(summary["observation_events"], 1)
            self.assertEqual(summary["other_or_unrecorded_calls"], 1)
            self.assertEqual(summary["nonpassing_steps"][0]["operation_id"], "a"*32)
            self.assertEqual(summary["steps_requiring_review"], ["create"])
            self.assertFalse(summary["safe_to_retry_unknown"])
            self.assertNotIn("not-for", json.dumps(summary))
            self.assertIn("intent", inspect_journal(path)["steps"][0])
            path.write_text(path.read_text()+"{")
            partial = inspect_journal(path, compact=True)
            self.assertFalse(partial["journal_complete"])
            self.assertIsNone(partial["recorded_tool_calls"])

    def test_unfinished_original_and_inconsistent_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.jsonl"
            events = [
                {"event": "start", "run_id": "test-run", "suite": "case"},
                {"event": "intent", "step": "create", "tool": "box_create",
                 "mutation": True, "idempotency_key": "test-key"},
                {"event": "receipt", "step": "create", "operation_id": "b"*32},
            ]
            def write():
                path.write_text("".join(json.dumps(e)+"\n" for e in events))
            write()
            result = inspect_journal(path, compact=True)
            self.assertFalse(result["journal_complete"])
            self.assertEqual(result["pending_originals"],
                             [{"step": "create", "operation_id": "b"*32,
                               "verdict": "UNFINISHED"}])
            events.append({"event": "finish", "verdict": "FAIL", "tool_calls": 0})
            write()
            result = inspect_journal(path, compact=True)
            self.assertTrue(result["count_inconsistent"])
            self.assertIsNone(result["other_or_unrecorded_calls"])

    def test_compact_rejects_live_and_plan(self):
        entry = Path(__file__).with_name("mcp_acceptance.py")
        for args in (["--compact"], ["--compact", "--plan", "smoke"]):
            result = subprocess.run([sys.executable, str(entry), *args],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
