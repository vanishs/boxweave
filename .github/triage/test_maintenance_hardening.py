import unittest
from unittest.mock import Mock
from prefilter import filter_work
from release_index import Index, key, validate, TTL
from receipts import settled_work
from batch_gate import may_continue
from test_receipts import snapshot, origin, artifact_name, fingerprint
from work_identity import work_identity
from gate import REPOSITORY_ID


class HardeningTest(unittest.TestCase):
    def test_only_proven_settled_work_is_removed(self):
        load = Mock(return_value={"fixture": True})
        settled = Mock(side_effect=[True, ValueError("unavailable"), False])
        prs, issues, skipped, degraded = filter_work([12, 13], [{"number": 42, "release_id": 9}], True, False,
                                                     read=load, settled=settled)
        self.assertEqual(([13], [{"number": 42, "release_id": 9}], 1, 1), (prs, issues, skipped, degraded))
        self.assertEqual(("issue", 42, {"fixture": True}, "apply", "release", 9), settled.call_args.args)

    def test_apply_requires_publisher_state_and_commands_are_not_prefiltered(self):
        data = snapshot()
        data["report"][0]["comments"]["pageInfo"] = {"hasPreviousPage": False}
        identity = work_identity("issue", 42, data, "apply")
        name = artifact_name("issue", 42, identity["work_sha256"])
        artifact = {"name": name, "expired": False, "workflow_run": {"id": 123,
                    "repository_id": REPOSITORY_ID, "head_repository_id": REPOSITORY_ID,
                    "head_branch": "v1", "head_sha": "a" * 40}}
        target = {"name": "apply-maintenance-issue (42) / ct-assess-42", "status": "completed", "conclusion": "success",
                  "steps": [{"name": n, "conclusion": "success"} for n in [
                      "Persist attempt reservation before inference", "Preview decision without publishing",
                      "Persist sanitized outcome witness"]]}
        publisher = {"name": "apply-maintenance-issue (42) / ct-publish-42", "status": "completed", "conclusion": "success",
                     "steps": [{"name": n, "conclusion": "success"} for n in [
                         "Persist publication outcome", "Persist conversation state", "Confirm conversation state visibility"]]}
        for jobs, expected in [([target], False), ([target, publisher], True)]:
            fetch = Mock(side_effect=[{"total_count": 1, "artifacts": [artifact]}, origin(),
                                      {**origin(), "status": "completed"}, {"total_count": len(jobs), "jobs": jobs}])
            self.assertEqual(expected, settled_work("issue", 42, data, "apply", fetch=fetch))
        data["report"][0]["comments"]["nodes"] = [{"body": "/triage mute"}]
        fetch = Mock(side_effect=AssertionError("commands must reach the state path"))
        self.assertFalse(settled_work("issue", 42, data, "apply", fetch=fetch))

    def test_release_index_refresh_filter_and_identity(self):
        release = {"id": 9, "source": "a"*40, "base_source": "b"*40, "notes_sha256": "c"*64,
                   "published_at": "2026-12-06T00:00:00Z"}
        scan = Mock(return_value=[{"number": 42}, {"number": 99}])
        first = Index(now=100)
        self.assertEqual([{"number": 42}], first.candidates(release, [42], scan))
        scan.assert_called_once_with(release, None)
        retained = validate({"schema": 1, "run_id": 123, "entries": first.used}, 123, 101)
        later = Index(now=101, entries=retained)
        self.assertEqual([{"number": 99}], later.candidates(release, [99], scan))
        self.assertEqual(1, later.hits)
        self.assertEqual(1, scan.call_count)
        self.assertNotEqual(key(release), key({**release, "notes_sha256": "d"*64}))
        self.assertEqual({}, validate({"schema": 1, "run_id": 123, "entries": first.used}, 123, 100+TTL))

    def test_batch_stops_on_model_or_unknown_but_not_publisher_only_failure(self):
        def job(name, conclusion):
            return {"name": f"apply-pr (42) / {name}", "status": "completed", "conclusion": conclusion}
        target = job("ct-assess-42", "success")
        publish = job("ct-publish-42", "failure")
        self.assertTrue(may_continue("skipped", "failure", [target, publish]))
        self.assertFalse(may_continue("skipped", "failure", [job("ct-assess-42", "failure"), publish]))
        self.assertFalse(may_continue("failure", "skipped", []))
        self.assertFalse(may_continue("skipped", "failure", []))
        self.assertTrue(may_continue("success", "skipped", []))


if __name__ == "__main__":
    unittest.main()
