"""P2 regression: fork metadata, eligibility, and semantic revisions."""
import copy
import unittest
from unittest.mock import Mock

from gate import decide, REPOSITORY, REPOSITORY_ID
from receipts import fingerprint, artifact_listing
from test_gate import event, item, pr, user
from test_receipts import snapshot
from work_identity import work_identity

HEAD = "b" * 40


def prepared():
    data = snapshot()
    data["report"][0].update({"baseRefName": "v1", "isDraft": False, "headRefOid": HEAD,
                              "findings": {"nodes": []}})
    return data


def review(login="reviewer", role="User", head=HEAD, state="CHANGES_REQUESTED", body="Substantive finding"):
    return {"author": {"login": login, "__typename": role}, "state": state, "body": body,
            "submittedAt": "2026-12-06T00:00:00Z", "commit": {"oid": head}, "comments": {"nodes": []}}


class PRPolicyTest(unittest.TestCase):
    def test_opt_in_schedule_and_fork_metadata(self):
        external = {**pr(), "head": {"repo": {"id": 999, "full_name": "contributor/fork"}, "sha": HEAD}}
        live = Mock(return_value=external)
        args = ("schedule", event(None), "vanishs", "refs/heads/v1", "1")
        self.assertIsNone(decide(*args, scheduled_number=42, mode="apply", apply_enabled=True, lookup_pr=live)[0])
        self.assertEqual(("pull_request", 42), decide(*args, scheduled_number=42, mode="apply",
                         apply_enabled=True, prs_enabled=True, lookup_pr=live)[0])
        for change in [{"draft": True}, {"state": "closed"}, {"user": user("vanishs")},
                       {"base": {"ref": "main", "repo": {"id": REPOSITORY_ID, "full_name": REPOSITORY}}},
                       {"base": {"ref": "v1", "repo": {"id": 999, "full_name": REPOSITORY}}}]:
            self.assertIsNone(decide(*args, scheduled_number=42, mode="apply", apply_enabled=True,
                                     prs_enabled=True, lookup_pr=Mock(return_value={**external, **change}))[0])

    def test_event_never_grants_fork_code_authority(self):
        for name in ["pull_request", "pull_request_target", "workflow_run", "pull_request_review"]:
            self.assertIsNone(decide(name, event("opened", pull_request=pr()), "contributor",
                "refs/heads/v1", "1", mode="apply", apply_enabled=True, prs_enabled=True)[0])
        dispatch = event(None, inputs={"kind": "pull_request", "number": "42"})
        self.assertIsNone(decide("workflow_dispatch", dispatch, "vanishs", "refs/heads/v1", "1",
                                 mode="apply", apply_enabled=True, prs_enabled=True)[0])

    def test_pr_comment_checks_live_scope_and_author(self):
        payload = event("created", issue=item(pull_request={"url": "ignored"}),
                        comment={"user": user(), "body": "New explanation"})
        args = ("issue_comment", payload, "contributor", "refs/heads/v1", "1")
        self.assertEqual(("pull_request", 42), decide(*args, mode="apply", apply_enabled=True, prs_enabled=True,
                                                    lookup_pr=Mock(return_value=pr()))[0])
        self.assertIsNone(decide(*args, mode="apply", apply_enabled=True, prs_enabled=True,
                                 lookup_pr=Mock(return_value=pr("vanishs")))[0])
        self.assertIsNone(decide(*args, mode="apply", apply_enabled=True, prs_enabled=False)[0])

    def test_only_meaningful_current_head_review_changes_revision(self):
        data = prepared()
        before = fingerprint("pull_request", 42, data)
        report = data["report"][0]
        report["findings"]["nodes"] = [
            review("vanishs"), review("other-bot", "Bot"), review("coderabbitai[bot]", "User"),
            review(head="c" * 40), review(state="PENDING"),
            review("coderabbitai[bot]", "Bot", state="COMMENTED", body="Review limit reached"),
            review(state="COMMENTED", body=""),
        ]
        report["mergeable"] = "CONFLICTING"
        report["reviewDecision"] = "REVIEW_REQUIRED"
        self.assertEqual(before, fingerprint("pull_request", 42, data))
        report["findings"]["nodes"].append(review("coderabbitai", "Bot"))
        current = fingerprint("pull_request", 42, data)
        self.assertNotEqual(before, current)
        report["headRefOid"] = "d" * 40
        self.assertNotEqual(current, fingerprint("pull_request", 42, data))

    def test_reopen_and_apply_identity(self):
        data = prepared()
        preview = work_identity("pull_request", 42, data)
        apply = work_identity("pull_request", 42, data, "apply")
        self.assertNotEqual(preview["work_sha256"], apply["work_sha256"])
        data["report"][0]["reopenHistory"]["nodes"] = [{"id": "RE_fixture"}]
        self.assertNotEqual(apply["work_sha256"], work_identity("pull_request", 42, data, "apply")["work_sha256"])
        name = "ct-plan-v1-pull_request-42-" + "a" * 64 + "-123"
        self.assertEqual([], artifact_listing(name, Mock(return_value={"total_count": 0, "artifacts": []})))


if __name__ == "__main__":
    unittest.main()
