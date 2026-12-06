import hashlib
import unittest
from unittest.mock import Mock

from reconcile_publication import inspect_effects, inventory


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

    def test_inventory_bounded_and_complete(self):
        loader = Mock(side_effect=[[{}] * 100, [{}]])
        self.assertEqual(101, len(inventory("route", loader)))
        with self.assertRaises(ValueError):
            inventory("route", Mock(return_value=[{}] * 100))


if __name__ == "__main__":
    unittest.main()
