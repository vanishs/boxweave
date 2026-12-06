import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from run_summary import outcome_summary, publication_summary, main, UNKNOWN


class SummaryTest(unittest.TestCase):
    def test_dedup_no_inference(self):
        row = dict(outcome_summary({"CT_GATE": "success", "CT_ELIGIBLE": "true",
                   "CT_PREPARED": "success", "CT_RECEIPT": "success", "CT_READY": "false",
                   "CT_MODEL_STEP": "skipped"}, {}))
        self.assertEqual("1", row["Prior attempt blocked"])
        self.assertEqual("0", row["CLI invocations (attempted)"])
        self.assertEqual("not started", row["Decision status"])

    def test_missing_or_malformed_witness_not_zero(self):
        row = dict(outcome_summary({"CT_MODEL_STEP": "failure"},
                                   {"status": "failed", "failure_kind": "untrusted\\ntext",
                                    "cli_invocations": True, "input_tokens": -1}))
        self.assertEqual(UNKNOWN, row["CLI invocations (attempted)"])
        self.assertEqual(UNKNOWN, row["Input tokens"])
        self.assertEqual(UNKNOWN, row["Failure kind"])
        self.assertEqual(UNKNOWN, row["Billed credits"])

    def test_validated_decision_not_published_and_quota_unknown(self):
        env = {"CT_MODEL_STEP": "success", "CT_MODE": "apply"}
        row = dict(outcome_summary(env, {"status": "decision_validated", "cli_invocations": 1,
                                        "model_calls": 2, "input_tokens": 12, "output_tokens": 3}))
        self.assertEqual("1", row["CLI invocations (attempted)"])
        self.assertEqual("12", row["Input tokens"])
        self.assertEqual("not performed in assessment job", row["Publication"])
        self.assertEqual(UNKNOWN, row["Billed credits"])

    def test_partial_publication_is_not_zero(self):
        row = dict(publication_summary({"CT_PUBLISH_STEP": "failure"},
                   {"status": "needs_review", "published": False, "completed": [{}], "recovered": []}))
        self.assertEqual(UNKNOWN, row["Published (verified new effect)"])
        self.assertEqual("1", row["Completed effects observed"])
        row = dict(publication_summary({"CT_PUBLISH_STEP": "success"},
                   {"status": "verified", "published": False, "completed": [], "recovered": []}))
        self.assertEqual("0", row["Published (verified new effect)"])

    def test_render_is_metadata_only(self):
        with tempfile.TemporaryDirectory() as directory:
            witness = Path(directory) / "outcome.json"
            summary = Path(directory) / "summary.md"
            witness.write_text(json.dumps({"schema": 2, "status": "failed",
                "failure_kind": "quota_denied", "cli_invocations": 1,
                "raw_report": "SECRET REPORT CONTENT", "input_tokens": None}))
            with patch.dict("os.environ", {"CT_SUMMARY_LANE": "assessment",
                 "CT_WITNESS": str(witness), "GITHUB_STEP_SUMMARY": str(summary),
                 "CT_MODEL_STEP": "failure", "CT_JOB_STATUS": "failure"}, clear=True):
                main()
            data = summary.read_text()
            self.assertIn("| Failure kind | quota_denied |", data)
            self.assertIn("| Input tokens | unavailable |", data)
            self.assertNotIn("SECRET REPORT CONTENT", data)
