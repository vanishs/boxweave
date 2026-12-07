"""Final integration regressions; no new mandatory workflow."""
import argparse
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context, scope, verification
from harness.common import HarnessError


def discover(query):
    return context.run(argparse.Namespace(query=query, path=[], all=False,
                                          limit=3, compact=True), ROOT)[0]["assets"]


class FinalReviewTests(unittest.TestCase):
    def test_cross_domain_ambiguity_and_technical_routes(self):
        for text in ("job interview tips", "release a song", "packing boxes for moving house",
                     "family calendar", "explain BDH optimization"):
            with self.subTest(text=text):
                self.assertEqual(discover(text), [])
        for text, expected in (("job failure", "tool.ci-run-report"),
                               ("release a stable build", "knowledge.release"),
                               ("release version", "knowledge.release"),
                               ("CI failure", "skill.verification")):
            with self.subTest(text=text):
                self.assertIn(expected, [a["id"] for a in discover(text)])

    def test_mixed_task_keeps_ci_and_continuation(self):
        ids = [row["id"] for row in discover("任务接续时 CI 失败，需要查原始记录")]
        self.assertIn("skill.task-resume", ids)
        self.assertTrue({"skill.verification", "tool.ci-run-report"}.intersection(ids))

    def test_second_corpus_retained_regression(self):
        # J was evaluated after correction by the same evaluator, not a blind
        # independent Agent test. Preserve its observed useful results.
        for case_id, query, acceptable in json.loads((ROOT / "dev/evals/p10_fresh.json").read_text()):
            with self.subTest(case=case_id):
                ids = [row["id"] for row in discover(query)]
                if acceptable:
                    self.assertTrue(ids and ids[0] in acceptable, ids)
                else:
                    self.assertEqual(ids, [])

    def test_scope_timeout_is_explicit_local_error(self):
        with patch.object(scope.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 15)):
            with self.assertRaisesRegex(HarnessError, "scope remains unknown"):
                scope.git(ROOT, "rev-parse", "HEAD")

    def test_doc_audit_fixture_selects_actual_source_change_only(self):
        for path, expected in (("dev/doc_audit.py", True), ("scripts/test_doc_audit.py", True),
                               (".agents/skills/boxweave-verification/references/evidence.md", False)):
            with self.subTest(path=path):
                with patch.object(verification, "changed_paths", return_value=("a" * 40, [path])):
                    result = verification.plan(ROOT)
                self.assertEqual("doc-audit-fixture" in result["recommended_local_checks"], expected)
        self.assertEqual(verification.CHECKS["doc-audit-fixture"],
                         ("python", "dev/harness/check_runner.py", "test_doc_audit.py"))

    def test_frozen_baseline_and_indexed_original_retention(self):
        # Works on shallow checkouts: original paths/blobs come from the
        # existing frozen census, not a network fetch or history scan.
        docs = ROOT / "docs/development"
        baseline = json.loads((docs / "BDH_P0_ASSET_BASELINE.json").read_text())
        mapping = json.loads((docs / "BDH_P2_ASSET_DISPOSITION.json").read_text())
        original = {r["path"]: r["blob"] for r in baseline["assets"]}
        retained = {r["path"]: r for r in mapping["assets"]}
        self.assertEqual(len(original), 340)
        self.assertEqual(len(baseline["assets"]), len(original))
        self.assertEqual(len(mapping["assets"]), len(retained))
        self.assertEqual({p: r["blob"] for p, r in retained.items()}, original)
        self.assertEqual(mapping["source_sha"], baseline["source_sha"])
        data = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "--stage", "-z"])
        index = {}
        for record in data.split(b"\0"):
            if not record:
                continue
            meta, name = record.split(b"\t", 1)
            mode, blob, stage = meta.decode("ascii").split()
            if stage == "0":
                index[name.decode("utf-8", errors="surrogateescape")] = (mode, blob)
        for path, row in retained.items():
            with self.subTest(path=path):
                target = row["retained_path"]
                self.assertIn(path, index)
                self.assertIn(target, index)
                self.assertIn(index[target][0], ("100644", "100755"))
                # In-place authorities were not migrated by BDH. They are
                # live inputs, not immutable archives. The frozen census
                # preserves their original blob identity at its source commit.
                # Explicitly retained copies and historical assets remain
                # byte-exact, including relocated authority originals.
                live_authority = (
                    row["disposition"] == "read-only-authority-or-integration"
                    and target == path and path in row["destinations"]
                )
                if not live_authority:
                    self.assertEqual(index[target][1], row["blob"])
                self.assertTrue((ROOT / target).is_file())
                for destination in row["destinations"]:
                    current = context.current_skill_path(destination)
                    self.assertTrue((ROOT / current).exists(), (destination, current))


if __name__ == "__main__":
    unittest.main()
