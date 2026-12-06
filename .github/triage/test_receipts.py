"""Credential-free receipt identity, provenance and fail-closed tests."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from gate import REPOSITORY_ID
from receipts import (WORKFLOW_ID, WORKFLOW_PATH, artifact_name, fingerprint,
                      prior_attempt, read_uploaded, reserve, original_status, complete_inventory)
from work_identity import work_identity, effect_identity


def snapshot():
    return {"report": [{"author": {"login": "contributor", "__typename": "User"},
                        "number": 42, "id": "I_fixture", "closed": False, "title": "Report",
                        "body": "Evidence", "reopenHistory": {"nodes": []},
                        "comments": {"nodes": []}}, []], "started": 1, "state": {}}


def origin():
    return {"id": 123, "workflow_id": WORKFLOW_ID, "path": WORKFLOW_PATH,
            "event": "issue_comment", "head_branch": "v1", "run_attempt": 1,
            "repository": {"id": REPOSITORY_ID}, "head_repository": {"id": REPOSITORY_ID},
            "head_sha": "a" * 40}


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.digest = fingerprint("issue", 42, snapshot())
        self.name = artifact_name("issue", 42, self.digest)
        self.artifact = {"name": self.name, "expired": False,
                         "workflow_run": {"id": 123, "repository_id": REPOSITORY_ID,
                                          "head_repository_id": REPOSITORY_ID,
                                          "head_branch": "v1", "head_sha": "a" * 40}}

    def listing(self, *items):
        return {"total_count": len(items), "artifacts": list(items)}

    def test_fingerprint_stable_across_runner_state(self):
        data = snapshot()
        data["started"] = 987
        data["state"] = {"seen": ["ignored"]}
        data["report"][1] = [{"name": "unrelated label"}]
        self.assertEqual(self.digest, fingerprint("issue", 42, data))
        for field, value in [("title", "Different"), ("body", "Changed"),
                             ("comments", {"nodes": [{"id": "new", "body": "details",
                                                        "author": {"login": "contributor", "__typename": "User"}}]})]:
            changed = snapshot()
            changed["report"][0][field] = value
            self.assertNotEqual(self.digest, fingerprint("issue", 42, changed))
        with self.assertRaises(ValueError):
            fingerprint("issue", 43, snapshot())

    def test_semantic_revision_ignores_bot_owner_labels_and_churn(self):
        data = snapshot()
        report = data["report"][0]
        report["labels"] = {"nodes": [{"name": "bug"}]}
        report["mergeable"] = "UNKNOWN"
        report["comments"]["nodes"] = [
            {"id": "bot", "body": "CT response", "author": {"login": "github-actions[bot]", "__typename": "Bot"}},
            {"id": "owner", "body": "Owner note", "author": {"login": "vanishs", "__typename": "User"}},
            {"id": "command", "body": "/triage reassess", "author": {"login": "contributor", "__typename": "User"}},
        ]
        self.assertEqual(self.digest, fingerprint("issue", 42, data))
        report["reopenHistory"]["nodes"] = [{"id": "RE_first"}]
        first = fingerprint("issue", 42, data)
        self.assertNotEqual(self.digest, first)
        report["reopenHistory"]["nodes"] = [{"id": "RE_second"}]
        self.assertNotEqual(first, fingerprint("issue", 42, data))

    def test_context_and_effect_separation(self):
        data = snapshot()
        variants = [work_identity("issue", 42, data),
                    work_identity("issue", 42, data, "apply"),
                    work_identity("issue", 42, data, "apply", "release", 999),
                    work_identity("issue", 42, data, "apply", "release", 1000),
                    work_identity("issue", 42, data, "preview", "reassess", 555)]
        self.assertEqual(5, len({entry["work_sha256"] for entry in variants}))
        self.assertEqual(1, len({entry["revision_sha256"] for entry in variants}))
        work = variants[1]["work_sha256"]
        self.assertNotEqual(effect_identity(work, "label", "bug"), effect_identity(work, "comment", "bug"))
        for mode, purpose, context_id in [("bad", "ordinary", 0), ("apply", "ordinary", 1),
                                           ("apply", "release", 0), ("preview", "reassess", True)]:
            with self.assertRaises(ValueError):
                work_identity("issue", 42, data, mode, purpose, context_id)

    def test_current_pr_review_change_not_ci_churn(self):
        data = snapshot()
        report = data["report"][0]
        report.update({"isDraft": False, "baseRefName": "v1", "headRefOid": "b" * 40})
        first = fingerprint("pull_request", 42, data)
        report.update({"mergeable": "CONFLICTING", "reviewDecision": "REVIEW_REQUIRED",
                       "reviewRequests": {"nodes": [{"requestedReviewer": {"login": "x"}}]}})
        self.assertEqual(first, fingerprint("pull_request", 42, data))
        report["findings"] = {"nodes": [{"author": {"login": "coderabbitai[bot]", "__typename": "Bot"},
                                       "state": "CHANGES_REQUESTED", "body": "finding",
                                       "submittedAt": "2026-12-06T00:00:00Z",
                                       "commit": {"oid": "b" * 40}, "comments": {"nodes": []}}]}
        self.assertNotEqual(first, fingerprint("pull_request", 42, data))

    def test_incomplete_human_history_fails_closed(self):
        data = snapshot()
        data["report"][0]["comments"]["pageInfo"] = {"hasPreviousPage": True}
        with self.assertRaises(ValueError):
            fingerprint("issue", 42, data)

    def test_prepared_owner_closed_or_bad_pr_rejected(self):
        for patch in [{"author": {"login": "vanishs", "__typename": "User"}},
                      {"author": {"login": "bot[bot]", "__typename": "Bot"}},
                      {"closed": True}]:
            data = snapshot()
            data["report"][0].update(patch)
            with self.assertRaises(ValueError):
                fingerprint("issue", 42, data)
        data = snapshot()
        data["report"][0].update({"isDraft": False, "baseRefName": "v1", "headRefOid": "b" * 40})
        first = fingerprint("pull_request", 42, data)
        data["report"][0]["headRefOid"] = "c" * 40
        self.assertNotEqual(first, fingerprint("pull_request", 42, data))
        data["report"][0]["baseRefName"] = "main"
        with self.assertRaises(ValueError):
            fingerprint("pull_request", 42, data)

    def test_trusted_receipt_blocks_even_failed_run(self):
        run = {**origin(), "conclusion": "failure"}
        fetch = Mock(side_effect=[self.listing(self.artifact), run])
        self.assertEqual(123, prior_attempt(self.name, fetch))

    def test_original_attempt_queried_after_rerun(self):
        fetch = Mock(side_effect=[self.listing(self.artifact), origin()])
        self.assertEqual(123, prior_attempt(self.name, fetch))
        self.assertTrue(fetch.call_args.args[0].endswith("/actions/runs/123/attempts/1"))

    def test_pr_or_other_workflow_cannot_poison_receipt(self):
        for patch in [{"event": "pull_request"}, {"event": "pull_request_target"},
                      {"workflow_id": 99}, {"path": ".github/workflows/other.yml"},
                      {"head_branch": "contributor"}, {"run_attempt": 2},
                      {"head_repository": {"id": 1}}, {"repository": {"id": 1}},
                      {"head_sha": "f" * 40}]:
            fetch = Mock(side_effect=[self.listing(self.artifact), {**origin(), **patch}])
            self.assertIsNone(prior_attempt(self.name, fetch))

    def test_expired_or_fork_artifact_not_a_receipt(self):
        expired = {**self.artifact, "expired": True}
        fork = copy.deepcopy(self.artifact)
        fork["workflow_run"]["head_repository_id"] = 1
        fetch = Mock(return_value=self.listing(expired, fork))
        self.assertIsNone(prior_attempt(self.name, fetch))
        self.assertEqual(1, fetch.call_count)

    def test_partial_or_wrong_name_fails_closed(self):
        for result in [{"total_count": 101, "artifacts": []},
                       self.listing({**self.artifact, "name": "other"})]:
            with self.assertRaises(ValueError):
                prior_attempt(self.name, Mock(return_value=result))

    def test_uploaded_receipt_visibility_and_provenance(self):
        entry = {**self.artifact, "id": 789}
        sleeper = Mock()
        fetch = Mock(side_effect=[self.listing(), self.listing(entry), origin()])
        self.assertEqual(origin(), read_uploaded(self.name, 789, 123, fetch=fetch, sleep=sleeper))
        sleeper.assert_called_once_with(2)
        self.assertTrue(fetch.call_args.args[0].endswith("/actions/runs/123/attempts/1"))

    def test_uploaded_receipt_missing_or_mismatched_blocks(self):
        entry = {**self.artifact, "id": 789}
        sleeper = Mock()
        fetch = Mock(return_value=self.listing())
        with self.assertRaises(ValueError):
            read_uploaded(self.name, 789, 123, fetch=fetch, sleep=sleeper)
        self.assertEqual(4, fetch.call_count)
        self.assertEqual(3, sleeper.call_count)
        for patch in [{"id": 124}, {"head_sha": "e" * 40}, {"run_attempt": 2},
                      {"head_branch": "other"}, {"repository": {"id": 1}}]:
            fetch = Mock(side_effect=[self.listing(entry), {**origin(), **patch}])
            with self.assertRaises(ValueError):
                read_uploaded(self.name, 789, 123, fetch=fetch, sleep=Mock())

    def test_invalid_expiration_is_not_treated_as_missing(self):
        for value in [None, "false", 0]:
            with self.assertRaises(ValueError):
                prior_attempt(self.name, Mock(return_value=self.listing({**self.artifact, "expired": value})))

    def job_result(self, preview="skipped", job_status="completed", run_status="completed"):
        run = {**origin(), "status": run_status}
        job = {"name": "ct-assess-42", "status": job_status, "steps": [
            {"name": "Persist attempt reservation before inference", "conclusion": "success"},
            {"name": "Preview decision without publishing", "status": "completed", "conclusion": preview}]}
        return run, {"total_count": 1, "jobs": [job]}

    def test_original_status_does_not_equate_step_success_with_publication(self):
        for preview, expected in [("skipped", "reserved_not_started"), ("success", "completed_step"),
                                  ("failure", "unknown"), ("cancelled", "unknown")]:
            self.assertEqual(expected, original_status(123, 42, Mock(side_effect=self.job_result(preview))))
        self.assertEqual("started", original_status(123, 42, Mock(side_effect=self.job_result(
            None, "in_progress", "in_progress"))))

    def test_recovery_only_when_original_never_started(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            for preview in ["failure", "success", "cancelled"]:
                fetch = Mock(side_effect=[self.listing(self.artifact), origin(), *self.job_result(preview)])
                with self.assertRaises(ValueError):
                    reserve("issue", 42, snapshot(), 456, path, fetch, recover_run=123)
                self.assertFalse((path / "attempt.json").exists())
            fetch = Mock(side_effect=[self.listing(self.artifact), origin(), *self.job_result()])
            name, old = reserve("issue", 42, snapshot(), 456, path, fetch, recover_run=123)
            self.assertEqual(self.name, name)
            self.assertIsNone(old)
            self.assertIn('"prior_runs": [123]', (path / "attempt.json").read_text())
            with self.assertRaises(ValueError):
                reserve("issue", 42, snapshot(), 456, path,
                        Mock(side_effect=[self.listing(self.artifact), origin()]), recover_run=124)

    def test_automatic_no_start_recovery_and_pagination(self):
        with tempfile.TemporaryDirectory() as root:
            fetch = Mock(side_effect=[self.listing(self.artifact), origin(), *self.job_result()])
            name, previous = reserve("issue", 42, snapshot(), 456, Path(root), fetch)
            self.assertEqual(self.name, name)
            self.assertIsNone(previous)
        pages = [{"total_count": 101, "jobs": [{"id": i} for i in range(1, 101)]},
                 {"total_count": 101, "jobs": [{"id": 101}]}]
        fetch = Mock(side_effect=pages)
        self.assertEqual(101, len(complete_inventory("jobs", "jobs", fetch)))
        self.assertTrue(fetch.call_args.args[0].endswith("&page=2"))
        pages[1]["jobs"] = [{"id": 100}]
        with self.assertRaises(ValueError):
            complete_inventory("jobs", "jobs", Mock(side_effect=pages))

    def test_verified_denial_is_distinct_from_unknown(self):
        run, jobs = self.job_result("failure")
        jobs["jobs"][0]["steps"].append({"name": "Persist sanitized outcome witness", "conclusion": "success"})
        artifacts = self.listing({"id": 789, "size_in_bytes": 100, "expired": False, "name": self.name + "-outcome-123"})
        data = {"schema": 2, "status": "failed", "mode": "preview", "published": False,
                "decision_present": False, "cli_invocations": 1, "failure_kind": "quota_denied"}
        for patch, expected in [({}, "denied_predecision"), ({"decision_present": True}, "unknown"),
                                ({"failure_kind": "timeout"}, "unknown")]:
            self.assertEqual(expected, original_status(123, 42, Mock(side_effect=[run, jobs, artifacts]),
                name=self.name, mode="preview", download=Mock(return_value={**data, **patch})))

    def test_reserve_only_after_complete_lookup(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            name, old = reserve("issue", 42, snapshot(), 456, path,
                                Mock(side_effect=[self.listing(self.artifact), origin(), *self.job_result("success")]))
            self.assertIsNone(name)
            self.assertEqual(123, old)
            self.assertFalse((path / "attempt.json").exists())
            name, old = reserve("issue", 42, snapshot(), 456, path,
                                Mock(return_value=self.listing()))
            self.assertEqual(self.name, name)
            self.assertIsNone(old)
            self.assertIn('"run_id": 456', (path / "attempt.json").read_text())
            self.assertNotIn("Evidence", (path / "attempt.json").read_text())


if __name__ == "__main__":
    unittest.main()
