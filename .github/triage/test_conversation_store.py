"""Metadata-only state restore and opt-in ingress tests."""
import unittest
from unittest.mock import Mock

from conversation_store import state_name, scope_identity, validate_state, restore
from gate import decide
from test_gate import event, item, user
from test_receipts import origin

SCOPE = "vanishs/boxweave/issue/42/report"


class ConversationTest(unittest.TestCase):
    def metadata(self):
        kind, number, digest = scope_identity(SCOPE)
        return {"schema": 1, "kind": kind, "number": number, "scope_sha256": digest,
                "run_id": 123, "state": {"seen": ["a" * 64], "muted": True, "processed": "b" * 64}}

    def test_metadata_only_and_scope(self):
        data = self.metadata()
        state = validate_state(data, SCOPE, 123)
        self.assertTrue(state["muted"])
        self.assertEqual([], state["replies"])
        for patch in [{"replies": ["raw"]}, {"seen": ["raw"]}, {"muted": "true"}]:
            with self.assertRaises(ValueError):
                validate_state({**data, "state": {**data["state"], **patch}}, SCOPE, 123)
        with self.assertRaises(ValueError):
            validate_state(data, "vanishs/boxweave/issue/43/report", 123)

    def test_restore_only_trusted_completed_state(self):
        name = state_name(SCOPE)
        artifact = {"name": name, "expired": False, "id": 9, "size_in_bytes": 123,
                    "workflow_run": {"id": 123, "repository_id": 1428014084, "head_repository_id": 1428014084,
                                     "head_branch": "v1", "head_sha": "a" * 40}}
        listing = {"total_count": 1, "artifacts": [artifact]}
        jobs = {"total_count": 1, "jobs": [{"name": "apply-issue / ct-assess-42", "status": "completed",
            "steps": [{"name": "Persist conversation state", "conclusion": "success"}]}]}
        download = Mock(return_value=self.metadata())
        result = restore(SCOPE, Mock(side_effect=[listing, origin(), jobs]), download)
        self.assertTrue(result["muted"])
        download.assert_called_once_with(9)
        download.reset_mock()
        self.assertIsNone(restore(SCOPE, Mock(side_effect=[listing, {**origin(), "event": "pull_request"}]), download))
        download.assert_not_called()
        with self.assertRaises(ValueError):
            restore(SCOPE, Mock(side_effect=[listing, origin(), {"total_count": 0, "jobs": []}]), download)
        download.assert_not_called()

    def test_apply_opt_in_and_reporter_followups(self):
        payload = event("created", issue=item(), comment={"user": user(), "body": "More evidence"})
        args = ("issue_comment", payload, "contributor", "refs/heads/v1", "1")
        self.assertIsNone(decide(*args)[0])
        self.assertIsNone(decide(*args, mode="apply")[0])
        live = Mock(return_value={"login": "contributor", "__typename": "User"})
        self.assertEqual(("issue", 42), decide(*args, mode="apply", apply_enabled=True, lookup=live)[0])
        self.assertIsNone(decide(*args, mode="apply", apply_enabled=True,
                                 lookup=Mock(return_value={"login": "vanishs", "__typename": "User"}))[0])
        payload["comment"]["user"] = user("other")
        self.assertIsNone(decide(*args, mode="apply", apply_enabled=True)[0])
        payload["issue"]["user"] = user("vanishs")
        self.assertIsNone(decide(*args, mode="apply", apply_enabled=True)[0])

    def test_discussion_separate_opt_in_and_pr_never_applies(self):
        payload = event("created", discussion=item())
        args = ("discussion", payload, "contributor", "refs/heads/v1", "1")
        self.assertIsNone(decide(*args, mode="apply", apply_enabled=True)[0])
        live = Mock(return_value={"login": "contributor", "__typename": "User"})
        self.assertEqual(("discussion", 42), decide(*args, mode="apply", apply_enabled=True,
                                                   discussions_enabled=True, lookup=live)[0])
        payload = event("created", issue=item(pull_request={"url": "ignored"}), comment={"user": user(), "body": "/triage"})
        self.assertIsNone(decide("issue_comment", payload, "contributor", "refs/heads/v1", "1",
                                 mode="apply", apply_enabled=True)[0])


if __name__ == "__main__":
    unittest.main()
