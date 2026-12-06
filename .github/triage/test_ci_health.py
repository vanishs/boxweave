import unittest
from unittest.mock import Mock

from ci_health import observe, allowed, WORKFLOW_ID, WORKFLOW_PATH
from gate import REPOSITORY_ID
from test_gate import event

SHA = "a" * 40
BRANCH = {"name": "v1", "commit": {"sha": SHA}}


def run(**fields):
    return {"id": 123, "run_number": 100, "run_attempt": 1, "workflow_id": WORKFLOW_ID,
            "path": WORKFLOW_PATH, "head_sha": SHA, "head_branch": "v1", "event": "push",
            "repository": {"id": REPOSITORY_ID}, "head_repository": {"id": REPOSITORY_ID},
            "status": "completed", "conclusion": "success", **fields}


def listing(*runs):
    return {"total_count": len(runs), "workflow_runs": list(runs)}


def jobs(*items):
    return {"total_count": len(items), "jobs": list(items)}


def core(conclusion):
    return {"name": "quality-gate", "status": "completed", "conclusion": conclusion}


class HealthTest(unittest.TestCase):
    def test_confirmed_core_failure_and_recovery(self):
        for result, expected in [("success", "green"), ("failure", "failed"), ("timed_out", "failed"),
                                 ("cancelled", "unknown"), ("skipped", "unknown")]:
            fetch = Mock(side_effect=[BRANCH, listing(run(conclusion=result)), jobs(core(result)), BRANCH])
            self.assertEqual(expected, observe(fetch)["state"])

    def test_latest_pending_never_archives(self):
        latest = run(id=124, run_number=101, status="in_progress", conclusion=None)
        fetch = Mock(side_effect=[BRANCH, listing(run(), latest), BRANCH])
        self.assertEqual("pending", observe(fetch)["state"])

    def test_other_failure_not_core_failure_or_recovery(self):
        fetch = Mock(side_effect=[BRANCH, listing(run(conclusion="failure")), jobs(core("success")), BRANCH])
        self.assertEqual("unknown", observe(fetch)["state"])

    def test_head_race_and_missing(self):
        changed = {"name": "v1", "commit": {"sha": "b" * 40}}
        self.assertEqual("unknown", observe(Mock(side_effect=[BRANCH, listing(run()), jobs(core("success")), changed]))["state"])
        self.assertEqual("unknown", observe(Mock(side_effect=[BRANCH, listing(), BRANCH]))["state"])

    def test_reject_wrong_source_and_incomplete_inventory(self):
        for patch in [{"head_sha": "b" * 40}, {"event": "pull_request"}, {"workflow_id": 2},
                      {"head_repository": {"id": 1}}]:
            with self.assertRaises(ValueError):
                observe(Mock(side_effect=[BRANCH, listing(run(**patch))]))
        with self.assertRaises(ValueError):
            observe(Mock(side_effect=[BRANCH, {"total_count": 1, "workflow_runs": []}]))

    def test_startup_failure_requires_zero_jobs(self):
        self.assertEqual("failed", observe(Mock(side_effect=[
            BRANCH, listing(run(conclusion="startup_failure")), jobs(), BRANCH]))["state"])

    def test_only_trusted_board_ingress(self):
        args = (event(None, inputs={"kind": "board"}), "workflow_dispatch", "vanishs", "refs/heads/v1", "1", "")
        self.assertTrue(allowed(*args))
        for i, value in [(1, "pull_request"), (2, "external"), (3, "refs/heads/other"), (4, "2"), (5, "true")]:
            changed = list(args)
            changed[i] = value
            self.assertFalse(allowed(*changed))


if __name__ == "__main__":
    unittest.main()
