import unittest
from unittest.mock import Mock, patch

from gate import decide, eligible_open_issue
from maintenance import inventory, plan_issue_work, mode, issues
from stable_release import stable_rows, observed_releases
from test_gate import event, user

ISSUE = {"number": 42, "state": "open", "user": user()}


class MaintenanceTest(unittest.TestCase):
    def test_empty_inventory_never_reads_release_or_model(self):
        unused = Mock(side_effect=AssertionError("unexpected release discovery"))
        self.assertEqual(([], [], [], []), inventory("daily", 1, lambda: [], lambda: [], unused, unused))

    def test_scan_and_explicit_backfill(self):
        unused = Mock(side_effect=AssertionError("unexpected release discovery"))
        self.assertEqual(([9], [42], [], []), inventory("scan", 0, lambda: [9], lambda: [42], unused))
        self.assertEqual(([9], [42], [], [{"number": 42, "release_id": 0}]),
                         inventory("backfill", 0, lambda: [9], lambda: [42], unused))
        self.assertEqual("backfill_apply", mode(event(None, inputs={"kind": "backfill_apply"}),
                         "workflow_dispatch", "vanishs", "refs/heads/v1", "1", ""))
        self.assertIsNone(mode(event(None, inputs={"kind": "backfill_apply"}),
                              "workflow_dispatch", "other", "refs/heads/v1", "1", ""))

    def test_release_priority_no_duplicate_work_and_rotation(self):
        releases = [{"id": 9}, {"id": 8}]
        candidate = Mock(side_effect=[[{"number": 42}], [{"number": 42}, {"number": 43}]])
        work = plan_issue_work([42, 43, 44], releases, candidate)
        self.assertEqual([{"number": 42, "release_id": 9}, {"number": 43, "release_id": 8},
                          {"number": 44, "release_id": 0}], work)
        self.assertEqual(work[1:] + work[:1], plan_issue_work([42, 43, 44], releases,
                         Mock(side_effect=[[{"number": 42}], [{"number": 43}]]), 1))
        with self.assertRaises(ValueError):
            plan_issue_work([42], releases, Mock(return_value=[{"number": 999}]))

    def test_degraded_release_never_partially_selects_invalid_candidates(self):
        warnings = []
        candidates = Mock(side_effect=[[{"number": 42}, {"number": 999}], [{"number": 43}]])
        work = plan_issue_work([42, 43], [{"id": 9}, {"id": 8}], candidates, on_degraded=warnings.append)
        self.assertEqual([{"number": 42, "release_id": 0}, {"number": 43, "release_id": 8}], work)
        self.assertEqual(1, len(warnings))

    def test_alternate_ordinary_and_release_without_duplicate_target(self):
        for seed, expected in [(0, 9), (1, 0)]:
            work = plan_issue_work([42], [{"id": 9}], Mock(return_value=[{"number": 42}]),
                                   seed=seed, alternate=True)
            self.assertEqual([{"number": 42, "release_id": expected}], work)

    def test_release_metadata_failure_isolation(self):
        warnings = []
        rows = {9: {"release_id": 9}, 8: {"release_id": 8}}
        good = {"id": 8, "published_at": "2026-12-04"}
        with patch("stable_release.journal"), patch("stable_release.stable_rows", return_value=rows), \
             patch("stable_release.verified_row", side_effect=[ValueError("stale"), good]):
            self.assertEqual([good], observed_releases(on_degraded=warnings.append))
        self.assertEqual(1, len(warnings))
        with patch("stable_release.journal", side_effect=ValueError("unavailable")):
            self.assertEqual([], observed_releases(on_degraded=warnings.append))
            with self.assertRaises(ValueError):
                observed_releases()

    def test_inventory_owner_and_pr_exclusion(self):
        rows = [ISSUE, {**ISSUE, "number": 43, "user": user("vanishs")},
                {**ISSUE, "number": 44, "pull_request": {"url": "ignored"}},
                {**ISSUE, "number": 45, "user": user("robot", "Bot")}]
        stats = dict(observed=0, excluded=0, other_ineligible=0)
        self.assertEqual([42], issues(Mock(return_value=rows), stats=stats))
        self.assertEqual(dict(observed=3, excluded=2, other_ineligible=0), stats)

    def test_scheduled_issue_rechecked_and_release_scope(self):
        args = ("schedule", event(None), "vanishs", "refs/heads/v1", "1")
        kwargs = {"scheduled_kind": "issue", "scheduled_number": 42, "release_id": 9,
                  "lookup_issue": Mock(return_value=ISSUE)}
        self.assertEqual(("issue", 42), decide(*args, **kwargs)[0])
        self.assertIsNone(decide(*args, **{**kwargs, "lookup_issue": Mock(return_value={**ISSUE, "state": "closed"})})[0])
        self.assertIsNone(decide(*args, **{**kwargs, "scheduled_kind": "pull_request"})[0])
        dispatch = ("workflow_dispatch", event(None, inputs={"kind": "backfill_apply"}), "vanishs", "refs/heads/v1", "1")
        self.assertIsNone(decide(*dispatch, mode="apply", **{**kwargs, "release_id": 0})[0])
        self.assertEqual(("issue", 42), decide(*dispatch, mode="apply", apply_enabled=True, **{**kwargs, "release_id": 0})[0])
        self.assertIsNone(decide(*dispatch, mode="apply", apply_enabled=True, **kwargs)[0])

    def test_only_published_stable_rows(self):
        data = {"format": 1, "intents": {"stable": {"state": "PUBLISHED", "plan": {"channel": "stable"}, "release_id": 9},
                "rc": {"state": "PUBLISHED", "plan": {"channel": "rc"}, "release_id": 8},
                "draft": {"state": "PUBLISHING", "plan": {"channel": "stable"}, "release_id": 10}}}
        self.assertEqual([9], list(stable_rows(data)))
        data["intents"]["duplicate"] = data["intents"]["stable"]
        with self.assertRaises(ValueError):
            stable_rows(data)


if __name__ == "__main__":
    unittest.main()
