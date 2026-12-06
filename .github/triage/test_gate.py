"""Credential-free regression of the gate used before Copilot setup."""
import unittest
from unittest.mock import Mock

from gate import decide, REPOSITORY, REPOSITORY_ID


def user(login="contributor", role="User"):
    return {"login": login, "type": role}


def event(action, **fields):
    return {"repository": {"full_name": REPOSITORY, "id": REPOSITORY_ID},
            "sender": user(), "action": action, **fields}


def item(login="contributor", **fields):
    return {"number": 42, "user": user(login), **fields}


class GateTest(unittest.TestCase):
    def check(self, name, payload, actor="contributor", ref="refs/heads/v1",
              attempt="1", lookup=None):
        lookup = lookup or Mock(side_effect=AssertionError("unexpected lookup"))
        return decide(name, payload, actor, ref, attempt, lookup)[0]

    def test_initial_reports(self):
        for name, action, key, kind in [
            ("issues", "opened", "issue", "issue"),
            ("issues", "reopened", "issue", "issue"),
            ("discussion", "created", "discussion", "discussion"),
            ("pull_request_target", "opened", "pull_request", "pull_request"),
            ("pull_request_target", "ready_for_review", "pull_request", "pull_request"),
        ]:
            for login in ["vanishs", "VANISHS", "contributor"]:
                with self.subTest(name=name, action=action, login=login):
                    target = item(login, draft=False, base={"ref": "v1"})
                    expected = (kind, 42) if login == "contributor" else None
                    self.assertEqual(expected, self.check(name, event(action, **{key: target})))

    def test_other_users_commenting_on_owner_reports_never_infer(self):
        for name, key, pr in [("issue_comment", "issue", False),
                              ("issue_comment", "issue", True),
                              ("discussion_comment", "discussion", False)]:
            for login in ["vanishs", "contributor"]:
                for text in ["/triage", "/triage reassess", "ordinary comment"]:
                    target = item(login)
                    if pr:
                        target["pull_request"] = {"url": "not used"}
                    payload = event("created", **{key: target},
                                    comment={"user": user(), "body": text})
                    kind = "pull_request" if pr else key
                    expected = (kind, 42) if login == "contributor" and text.startswith("/") else None
                    self.assertEqual(expected, self.check(name, payload))

    def test_owner_activity_on_external_report(self):
        payload = event("created", issue=item(), comment={"user": user("vanishs"), "body": "/triage"})
        self.assertIsNone(self.check("issue_comment", payload, actor="vanishs"))

    def test_draft_non_v1_and_synchronize(self):
        for action, draft, ref in [("opened", True, "v1"), ("opened", False, "main"),
                                   ("synchronize", False, "v1")]:
            self.assertIsNone(self.check("pull_request_target", event(
                action, pull_request=item(draft=draft, base={"ref": ref}))))

    def test_unknown_and_bot_authors(self):
        for author in [None, {}, user("robot[bot]"), user("robot", "Bot"), {"login": "unknown"}]:
            self.assertIsNone(self.check("issues", event("opened", issue={"number": 42, "user": author})))

    def test_bot_sender(self):
        payload = event("opened", issue=item())
        payload["sender"] = user("robot", "Bot")
        self.assertIsNone(self.check("issues", payload))

    def test_manual_author_lookup(self):
        for kind in ["issue", "pull_request", "discussion"]:
            for login in ["vanishs", "VANISHS", "contributor"]:
                lookup = Mock(return_value={"login": login, "__typename": "User"})
                payload = event(None, inputs={"kind": kind, "number": "42"})
                result = self.check("workflow_dispatch", payload, actor="vanishs", lookup=lookup)
                self.assertEqual((kind, 42) if login == "contributor" else None, result)
                lookup.assert_called_once_with(kind, 42)

    def test_invalid_manual_inputs(self):
        for kind, number in [("issue", "0"), ("issue", "-1"), ("issue", "1\n2"),
                             ("issue", "１２"), ("issue", "2147483648"), ("other", "42")]:
            self.assertIsNone(self.check("workflow_dispatch", event(
                None, inputs={"kind": kind, "number": number}), actor="vanishs"))

    def test_untrusted_ref_repo_rerun_and_dispatch_actor(self):
        payload = event("opened", issue=item())
        self.assertIsNone(self.check("issues", payload, ref="refs/heads/other"))
        self.assertIsNone(self.check("issues", payload, attempt="2"))
        payload["repository"]["id"] = 1
        self.assertIsNone(self.check("issues", payload))
        self.assertIsNone(self.check("workflow_dispatch", event(
            None, inputs={"kind": "issue", "number": "42"})))

    def test_lookup_failure_is_not_eligible(self):
        lookup = Mock(side_effect=ValueError("unavailable"))
        with self.assertRaises(ValueError):
            self.check("workflow_dispatch", event(None, inputs={"kind": "issue", "number": "42"}),
                       actor="vanishs", lookup=lookup)


if __name__ == "__main__":
    unittest.main()
