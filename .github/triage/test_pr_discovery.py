"""No API credentials or Copilot needed to exercise discovery."""
import unittest
from unittest.mock import Mock

from gate import REPOSITORY, REPOSITORY_ID
from pr_discovery import MAX_MATRIX, MAX_PAGES, PAGE_SIZE, assessment_targets, discover, run
from test_gate import pr, event, user


class DiscoveryTest(unittest.TestCase):
    def test_filters_and_deduplicates(self):
        valid = pr()
        other = {**pr(), "number": 43}
        records = [valid, valid, other, pr("vanishs"), pr("VANISHS"),
                   {**pr(), "user": user("robot", "Bot")},
                   {**pr(), "draft": True}, {**pr(), "state": "closed"},
                   {**pr(), "base": {"ref": "main", "repo": {"id": REPOSITORY_ID, "full_name": REPOSITORY}}},
                   {**pr(), "base": {"ref": "v1", "repo": {"id": 1, "full_name": REPOSITORY}}}]
        stats = dict(observed=0, excluded=0, other_ineligible=0)
        self.assertEqual([42, 43], discover(Mock(return_value=records), stats=stats))
        self.assertEqual(dict(observed=10, excluded=3, other_ineligible=4), stats)

    def test_pagination(self):
        first = [{**pr("vanishs"), "number": i} for i in range(1, PAGE_SIZE + 1)]
        loader = Mock(side_effect=[first, [pr()]])
        self.assertEqual([42], discover(loader))
        self.assertEqual(2, loader.call_count)

    def test_incomplete_inventory_fails(self):
        loader = Mock(return_value=[pr()] * PAGE_SIZE)
        with self.assertRaises(ValueError):
            discover(loader)
        self.assertEqual(MAX_PAGES, loader.call_count)
        for invalid in [{}, [None]]:
            with self.assertRaises(ValueError):
                discover(Mock(return_value=invalid))

    def test_untrusted_or_paused_never_queries(self):
        payload = event(None, inputs={"kind": "scan"})
        loader = Mock(side_effect=AssertionError("unexpected API request"))
        for name, actor, ref, attempt, pause in [
            ("pull_request_target", "vanishs", "refs/heads/v1", "1", ""),
            ("workflow_dispatch", "contributor", "refs/heads/v1", "1", ""),
            ("schedule", "vanishs", "refs/heads/other", "1", ""),
            ("schedule", "vanishs", "refs/heads/v1", "2", ""),
            ("schedule", "vanishs", "refs/heads/v1", "1", "true"),
        ]:
            self.assertIsNone(run(payload, name, actor, ref, attempt, pause, loader))
        loader.assert_not_called()

    def test_matrix_bound_and_manual_scan(self):
        numbers = list(range(1, MAX_MATRIX + 1))
        self.assertEqual(numbers, assessment_targets(numbers, "schedule"))
        self.assertEqual([], assessment_targets(numbers, "workflow_dispatch"))
        self.assertEqual([], assessment_targets([], "schedule"))
        self.assertEqual([], assessment_targets(None, "schedule"))
        with self.assertRaises(ValueError):
            assessment_targets(numbers + [MAX_MATRIX + 1], "schedule")

    def test_trusted_scan(self):
        for name in ["schedule", "workflow_dispatch"]:
            self.assertEqual([42], run(event(None, inputs={"kind": "scan"}), name, "vanishs",
                                      "refs/heads/v1", "1", "", Mock(return_value=[pr()])))


if __name__ == "__main__":
    unittest.main()
