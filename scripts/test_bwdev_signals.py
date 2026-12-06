"""Optional selected-evidence feedback; no legacy scan or effect."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import signals
from harness.common import HarnessError

SOURCE = "a" * 40
OP = "b" * 32


class SignalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)

    def report(self, name, data):
        path = self.path / name
        path.write_text(json.dumps(data))
        return str(path)

    def doctor(self):
        return {"status": "BLOCKED", "source": {"commit": SOURCE},
                "go_compatibility": {"status": "BELOW_MINIMUM", "installed": "1.22.2",
                                     "required": "1.26.10"},
                "blockers": ["go-compatible"], "private_log": "do not emit this"}

    def test_duplicate_projection_retains_digests_without_raw_content(self):
        data = self.doctor()
        a = self.report("a.json", data)
        data["private_log"] = "other private data"
        b = self.report("b.json", data)
        out, code = signals.summarize([("doctor", SOURCE, "fixture", a),
                                       ("doctor", SOURCE, "fixture", b),
                                       ("doctor", SOURCE, "fixture", a)])
        self.assertEqual(code, 0)
        self.assertEqual(out["distinct_projections"], 1)
        self.assertEqual(len(out["signals"][0]["input_sha256"]), 2)
        self.assertNotIn("private", json.dumps(out))
        self.assertEqual(out["signals"][0]["signal"]["facts"]["go"], "BELOW_MINIMUM")

    def test_conflicting_observations_remain_visible(self):
        a = self.report("a.json", self.doctor())
        other = self.doctor()
        other["go_compatibility"]["status"] = "UNKNOWN"
        b = self.report("b.json", other)
        out, code = signals.summarize([("doctor", SOURCE, "fixture", a),
                                       ("doctor", SOURCE, "fixture", b)])
        self.assertEqual(code, 1)
        self.assertEqual(out["conflicting_identities"], 1)
        self.assertEqual(out["distinct_projections"], 2)
        self.assertTrue(all(r["conflicting_projection"] for r in out["signals"]))

    def test_wrong_source_and_original_ref_are_rejected(self):
        a = self.report("a.json", self.doctor())
        with self.assertRaisesRegex(HarnessError, "source"):
            signals.summarize([("doctor", "c" * 40, "fixture", a)])
        with self.assertRaisesRegex(HarnessError, "identity"):
            signals.project("operation", {"operation": {"operation_id": OP}}, SOURCE, "c" * 32)

    def test_historical_ci_and_failed_local_evidence(self):
        data = {"scope": "ADVISORY_CI_DIAGNOSTICS", "source": SOURCE,
                "runs": [{"id": 123, "state": "FAIL", "attempt": 1,
                          "association": "LIVE_HEAD_CHANGED",
                          "original_executions": [{"state": "FAIL", "name": "private name"}]}]}
        ci = signals.project("ci", data, SOURCE, "123")
        self.assertEqual(ci["facts"]["association"], "LIVE_HEAD_CHANGED")
        self.assertEqual(ci["facts"]["failed_execution_count"], 1)
        self.assertIsNone(ci["facts"]["supplied_http_attempts"])
        data["runs"][0]["supplied_read_totals"] = {"http_attempts": 0, "response_bytes": 123}
        observed = signals.project("ci", data, SOURCE, "123")
        self.assertEqual(observed["facts"]["supplied_http_attempts"], 0)
        self.assertEqual(observed["facts"]["supplied_response_bytes"], 123)
        self.assertIsNone(observed["facts"]["supplied_signed_download_bytes"])
        self.assertNotIn("private name", json.dumps(ci))
        record = {"kind": "verification", "schema_version": 1,
                  "source_before": {"commit": SOURCE, "worktree": "clean"},
                  "source_after": {"commit": "b" * 40, "worktree": "clean"},
                  "binding": "UNBOUND", "result": "FAIL", "exit_code": 1, "output_bytes": 10}
        local = signals.project("verification", record, SOURCE, "local-check")
        self.assertEqual(local["binding"], "REPORTED_SOURCE_DRIFT")
        self.assertFalse(local["facts"]["clean_binding"])
        self.assertEqual(local["facts"]["result"], "FAIL")
        record["exit_code"] = 0
        with self.assertRaises(HarnessError):
            signals.project("verification", record, SOURCE, "local-check")

    def test_operation_receipt_is_not_output_consumption_or_source_proof(self):
        data = {"operation": {"operation_id": OP, "state": "SUCCEEDED"},
                "diagnostic": {"guest_exit_code": 0, "output_metadata": "RECORDED_NOT_LIVE_VERIFIED"},
                "transfer_progress": {"transfer_id": OP, "total_bytes": 100, "verified_prefix_bytes": 100,
                                      "chunk_bytes": 100, "state": "COMMITTED", "stage_released": True}}
        row = signals.project("operation", data, SOURCE, OP)
        self.assertEqual(row["binding"], "CALLER_ASSOCIATED")
        self.assertEqual(row["facts"]["output_metadata"], "RECORDED_NOT_LIVE_VERIFIED")
        self.assertEqual(row["facts"]["verified_prefix_bytes"], 100)
        self.assertIsNone(row["facts"]["snapshot_matches_operation"])
        data["transfer_progress"]["snapshot_matches_operation"] = False
        del data["transfer_progress"]["stage_released"]
        changed = signals.project("operation", data, SOURCE, OP)
        self.assertIs(changed["facts"]["snapshot_matches_operation"], False)
        self.assertIsNone(changed["facts"]["stage_released"])
        data["transfer_progress"]["verified_prefix_bytes"] = 101
        with self.assertRaises(HarnessError):
            signals.project("operation", data, SOURCE, OP)

    def test_correction_note_and_missing_context_are_not_promoted(self):
        row = signals.project("note", {"domain": "CLIENT", "outcome": "UNCERTAIN",
                              "code": "USER_CORRECTION"}, SOURCE, "PR244/comment")
        self.assertEqual(row["binding"], "CALLER_ASSOCIATED")
        self.assertEqual(row["facts"]["outcome"], "UNCERTAIN")
        ctx = signals.project("context", {"status": "REVIEW_REQUIRED", "assets": [],
                              "findings": [{"private_path": "hidden"}]}, SOURCE, "fixture")
        self.assertEqual(ctx["facts"]["finding_count"], 1)
        self.assertNotIn("hidden", json.dumps(ctx))

    def test_limits_invalid_json_and_nonregular_input(self):
        p = self.path / "bad.json"
        p.write_text('{"status":1,"status":2}')
        with self.assertRaises(HarnessError):
            signals.load(p)
        p.write_bytes(b"x" * (signals.MAX_INPUT + 1))
        with self.assertRaises(HarnessError):
            signals.load(p)
        alias = self.path / "link"
        alias.symlink_to(p)
        with self.assertRaises(HarnessError):
            signals.load(alias)
        with self.assertRaises(HarnessError):
            signals.summarize([("doctor", SOURCE, "fixture", p)] * 9)

    def test_cli_does_not_import_legacy_or_write_inputs(self):
        path = self.report("doctor.json", self.doctor())
        before = Path(path).read_bytes()
        probe = ("import sys; from harness import cli; "
                 "code=cli.main(['--json','signal','--input','doctor',sys.argv[1],'fixture',sys.argv[2]]); "
                 "assert code==0; print('MODULES='+','.join(sorted(sys.modules)))")
        p = subprocess.run([sys.executable, "-c", probe, SOURCE, path], cwd=ROOT / "dev",
                           text=True, capture_output=True, check=True)
        modules = p.stdout.split("MODULES=")[-1].split(",")
        for name in ("learning", "episodes", "evolution", "feedback", "work", "workflow"):
            self.assertNotIn("harness." + name, modules)
        self.assertEqual(Path(path).read_bytes(), before)
        self.assertEqual([p.name for p in self.path.iterdir()], ["doctor.json"])


if __name__ == "__main__":
    unittest.main()
