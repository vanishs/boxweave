"""Credential-free receipt identity, provenance and fail-closed tests."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from gate import REPOSITORY_ID
from receipts import (WORKFLOW_ID, WORKFLOW_PATH, artifact_name, fingerprint,
                      prior_attempt, read_uploaded, reserve)


def snapshot():
    return {"report": [{"author": {"login": "contributor", "__typename": "User"},
                        "closed": False, "title": "Report", "body": "Evidence",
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
                             ("comments", {"nodes": [{"id": "new"}]})]:
            changed = snapshot()
            changed["report"][0][field] = value
            self.assertNotEqual(self.digest, fingerprint("issue", 42, changed))
        self.assertNotEqual(self.digest, fingerprint("issue", 43, snapshot()))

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

    def test_reserve_only_after_complete_lookup(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            name, old = reserve("issue", 42, snapshot(), 456, path,
                                Mock(side_effect=[self.listing(self.artifact), origin()]))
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
