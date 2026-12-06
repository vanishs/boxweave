import hashlib
import unittest
from unittest.mock import Mock

from reconcile_publication import inspect_effects, inventory, load_intent
from test_receipts import origin


class ReconciliationTest(unittest.TestCase):
    def test_genuine_comment_and_label_observed_not_replayed(self):
        marker = "a" * 64
        body = f"Explanation\n\n<!-- boxweave-ct-effect:{marker} -->"
        issue = {"number": 42, "node_id": "I_42", "user": {"type": "User", "login": "external"},
                 "labels": [{"name": "bug"}], "state": "closed", "state_reason": "completed"}
        plan = {"number": 42, "effects": [
            {"id": "b" * 64, "operation": "addLabelsToLabelable", "input": {"labelableId": "I_42"}, "names": ["bug"]},
            {"id": marker, "operation": "addComment", "input": {"subjectId": "I_42"},
             "body_sha256": hashlib.sha256(body.encode()).hexdigest()},
            {"id": "c" * 64, "operation": "closeIssue", "input": {"issueId": "I_42", "stateReason": "COMPLETED"}}
        ]}
        genuine = {"user": {"type": "Bot", "login": "github-actions[bot]"}, "body": body}
        self.assertTrue(all(e["observed"] for e in inspect_effects(plan, issue, [genuine])))
        fake = {"user": {"type": "User", "login": "external"}, "body": body}
        self.assertFalse(inspect_effects(plan, issue, [fake])[1]["observed"])
        with self.assertRaises(ValueError):
            inspect_effects(plan, issue, [genuine, genuine])
        with self.assertRaises(ValueError):
            inspect_effects(plan, {**issue, "user": {"type": "User", "login": "vanishs"}}, [])
        plan["effects"][2]["input"]["stateReason"] = "DUPLICATE"
        self.assertFalse(inspect_effects(plan, issue, [genuine])[2]["observed"])

    def test_pr_original_intent_and_effect_policy(self):
        run = {**origin(), "status": "completed"}
        jobs = {"total_count": 1, "jobs": [{"name": "apply-pr / ct-assess-42", "status": "completed",
            "steps": [{"name": "Persist sanitized publication intent", "conclusion": "success"}]}]}
        name = "ct-plan-v1-pull_request-42-" + "a" * 64 + "-123"
        artifacts = {"total_count": 1, "artifacts": [{"name": name, "expired": False, "id": 99, "size_in_bytes": 123}]}
        metadata = {"schema": 1, "kind": "pull_request", "number": 42, "run_id": 123,
                    "work_sha256": "a" * 64, "plan_sha256": "b" * 64, "effects": [
                    {"id": "c" * 64, "operation": "addLabelsToLabelable",
                     "input": {"labelableId": "PR_42"}, "names": ["bug"]}]}
        result = load_intent(123, 42, Mock(side_effect=[run, jobs, artifacts]), Mock(return_value=metadata))
        jobs["jobs"][0]["name"] = "apply-pr (42) / ct-assess-42"
        self.assertEqual(metadata, load_intent(123, 42, Mock(side_effect=[run, jobs, artifacts]), Mock(return_value=metadata)))
        self.assertEqual(metadata, result)
        issue = {"number": 42, "pull_request": {"url": "metadata only"}, "node_id": "PR_42",
                 "user": {"type": "User", "login": "external"}, "labels": [{"name": "bug"}]}
        self.assertTrue(inspect_effects(result, issue, [])[0]["observed"])
        with self.assertRaises(ValueError):
            inspect_effects(result, {**issue, "pull_request": None}, [])
        with self.assertRaises(ValueError):
            inspect_effects({**result, "effects": [{"id": "d" * 64, "operation": "closeIssue",
                            "input": {"issueId": "PR_42", "stateReason": "COMPLETED"}}]}, issue, [])
        with self.assertRaises(ValueError):
            load_intent(123, 42, Mock(side_effect=[run, jobs, artifacts]), Mock(return_value={**metadata, "kind": "issue"}))

    def test_inventory_bounded_and_complete(self):
        loader = Mock(side_effect=[[{}] * 100, [{}]])
        self.assertEqual(101, len(inventory("route", loader)))
        with self.assertRaises(ValueError):
            inventory("route", Mock(return_value=[{}] * 100))


if __name__ == "__main__":
    unittest.main()
