"""Credential-free regression of the gate used before Copilot setup."""
import unittest
from unittest.mock import Mock

from gate import decide, ingress_context, REPOSITORY, REPOSITORY_ID


def user(login="contributor", role="User"):
    return {"login": login, "type": role}


def event(action, **fields):
    return {"repository": {"full_name": REPOSITORY, "id": REPOSITORY_ID},
            "sender": user(), "action": action, **fields}


def item(login="contributor", **fields):
    return {"number": 42, "user": user(login), **fields}


def pr(login="contributor", **fields):
    return item(login, state="open", draft=False,
                base={"ref": "v1", "repo": {"id": REPOSITORY_ID, "full_name": REPOSITORY}},
                **fields)


class GateTest(unittest.TestCase):
    def check(self, name, payload, actor="contributor", ref="refs/heads/v1",
              attempt="1", lookup=None, lookup_pr=None, pause="", scheduled_number=0):
        lookup = lookup or Mock(side_effect=AssertionError("unexpected lookup"))
        lookup_pr = lookup_pr or Mock(side_effect=AssertionError("unexpected PR lookup"))
        return decide(name, payload, actor, ref, attempt, lookup, lookup_pr, pause,
                      scheduled_number)[0]

    def test_initial_reports(self):
        for name, action, key, kind in [
            ("issues", "opened", "issue", "issue"),
            ("issues", "reopened", "issue", "issue"),
            ("discussion", "created", "discussion", "discussion"),
        ]:
            for login in ["vanishs", "VANISHS", "contributor"]:
                with self.subTest(name=name, action=action, login=login):
                    target = item(login, draft=False, base={"ref": "v1"})
                    expected = (kind, 42) if login == "contributor" else None
                    self.assertEqual(expected, self.check(name, event(action, **{key: target})))

    def test_other_users_commenting_on_owner_reports_never_infer(self):
        for name, key, is_pr in [("issue_comment", "issue", False),
                              ("issue_comment", "issue", True),
                              ("discussion_comment", "discussion", False)]:
            for login in ["vanishs", "contributor"]:
                for text in ["/triage", "/triage reassess", "ordinary comment"]:
                    target = item(login)
                    if is_pr:
                        target["pull_request"] = {"url": "not used"}
                    payload = event("created", **{key: target},
                                    comment={"user": user(), "body": text})
                    kind = "pull_request" if is_pr else key
                    expected = (kind, 42) if login == "contributor" and text.startswith("/") else None
                    self.assertEqual(expected, self.check(name, payload, lookup_pr=Mock(return_value=pr())))

    def test_owner_activity_on_external_report(self):
        payload = event("created", issue=item(), comment={"user": user("vanishs"), "body": "/triage"})
        self.assertIsNone(self.check("issue_comment", payload, actor="vanishs"))

    def test_blocked_and_untrusted_pr_events(self):
        for name in ["pull_request_target", "pull_request", "workflow_run", "schedule"]:
            self.assertIsNone(self.check(name, event("opened", pull_request=pr())))

    def test_scheduled_target_rechecked(self):
        for login in ["contributor", "vanishs", "VANISHS"]:
            lookup = Mock(return_value=pr(login))
            target = self.check("schedule", event(None), actor="vanishs",
                                lookup_pr=lookup, scheduled_number=42)
            self.assertEqual(("pull_request", 42) if login == "contributor" else None, target)
            lookup.assert_called_once_with(42)
        for patch in [{"draft": True}, {"state": "closed"}, {"number": 43},
                      {"base": {"ref": "main", "repo": {"id": REPOSITORY_ID, "full_name": REPOSITORY}}},
                      {"user": user("robot[bot]", "Bot")}]:
            self.assertIsNone(self.check("schedule", event(None), scheduled_number=42,
                                         lookup_pr=Mock(return_value={**pr(), **patch})))

    def test_scheduled_number_cannot_override_other_events(self):
        payload = event("opened", issue=item())
        for name in ["issues", "workflow_dispatch", "pull_request", "workflow_run"]:
            self.assertIsNone(self.check(name, payload, scheduled_number=42))
        for number in [0, -1, 2147483648, True, "42"]:
            self.assertIsNone(self.check("schedule", event(None), scheduled_number=number))
        self.assertIsNone(self.check("schedule", event(None), scheduled_number=42, pause="true"))
        self.assertIsNone(self.check("schedule", event(None), scheduled_number=42, attempt="2"))

    def test_live_pr_scope_and_state(self):
        payload = event(None, inputs={"kind": "pull_request", "number": "42"})
        for patch in [{"draft": True}, {"state": "closed"}, {"number": 43},
                      {"base": {"ref": "main", "repo": {"id": REPOSITORY_ID, "full_name": REPOSITORY}}},
                      {"base": {"ref": "v1", "repo": {"id": 1, "full_name": REPOSITORY}}},
                      {"user": user("vanishs")}, {"user": user("robot", "Bot")}]:
            record = {**pr(), **patch}
            self.assertIsNone(self.check("workflow_dispatch", payload, actor="vanishs",
                                         lookup_pr=Mock(return_value=record)))
            comment = event("created", issue=item(pull_request={"url": "ignored"}),
                            comment={"user": user(), "body": "/triage"})
            self.assertIsNone(self.check("issue_comment", comment, lookup_pr=Mock(return_value=record)))

    def test_pause_is_fail_closed(self):
        payload = event("opened", issue=item())
        for setting in ["true", "TRUE", "1", "invalid", " false "]:
            self.assertIsNone(self.check("issues", payload, pause=setting))
        for setting in ["", "false", "FALSE"]:
            self.assertEqual(("issue", 42), self.check("issues", payload, pause=setting))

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
                live_pr = Mock(return_value=pr(login))
                result = self.check("workflow_dispatch", payload, actor="vanishs", lookup=lookup,
                                    lookup_pr=live_pr)
                self.assertEqual((kind, 42) if login == "contributor" else None, result)
                if kind == "pull_request":
                    live_pr.assert_called_once_with(42)
                    lookup.assert_not_called()
                else:
                    lookup.assert_called_once_with(kind, 42)
                    live_pr.assert_not_called()

    def test_invalid_manual_inputs(self):
        for kind, number in [("issue", "0"), ("issue", "042"), ("issue", "0" * 5000),
                             ("issue", "-1"), ("issue", "1\n2"),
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

    def test_ingress_context_is_canonical_and_owner_recovery_only(self):
        self.assertEqual(("ordinary", 0, 0), ingress_context("schedule", event(None), "vanishs"))
        payload = event("created", comment={"id": 123, "body": "/triage reassess"})
        self.assertEqual(("reassess", 123, 0), ingress_context("issue_comment", payload, "contributor"))
        with self.assertRaises(ValueError):
            ingress_context("issue_comment", event("created", comment={"id": "123", "body": "/triage"}), "contributor")
        for value in ["0123", "-1", "1\n2", "１２", "0", "9223372036854775808"]:
            with self.assertRaises(ValueError):
                ingress_context("workflow_dispatch", event(None, inputs={"recover_run": value}), "vanishs")
        manual = event(None, inputs={"recover_run": "123"})
        self.assertEqual(("ordinary", 0, 123), ingress_context("workflow_dispatch", manual, "vanishs"))
        with self.assertRaises(ValueError):
            ingress_context("workflow_dispatch", manual, "contributor")

    def test_lookup_failure_is_not_eligible(self):
        lookup = Mock(side_effect=ValueError("unavailable"))
        with self.assertRaises(ValueError):
            self.check("workflow_dispatch", event(None, inputs={"kind": "issue", "number": "42"}),
                       actor="vanishs", lookup=lookup)


if __name__ == "__main__":
    unittest.main()
