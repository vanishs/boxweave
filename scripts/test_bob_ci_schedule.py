import unittest

from bob_ci_schedule import classify, classify_pages

HEAD = "a" * 40


def page(run_id, conclusion="success", total=1):
    run = dict(id=run_id, head_sha=HEAD, name="quality-gate" if run_id == 1 else "other",
               status="completed" if conclusion else "queued", conclusion=conclusion)
    return dict(total_count=total, check_runs=[run])


class SavedChecksTests(unittest.TestCase):
    def test_success_needs_complete_pages_and_unique_required_result(self):
        pages = [page(1, total=2), page(2, "skipped", total=2)]
        result = classify_pages(pages, "v1", HEAD, ["quality-gate"])
        self.assertEqual(result["verdict"], "OBSERVED_SUCCESS")
        self.assertEqual(result["skipped_count"], 1)
        self.assertFalse(result["pass"] or result["dispatch"])
        self.assertEqual(classify_pages(pages[:1], "v1", HEAD)["verdict"], "OPEN")
        for required in ("absent", "other"):
            self.assertEqual(classify_pages(pages, "v1", HEAD, [required])["verdict"], "OPEN")
        pages[1]["check_runs"][0].update(name="quality-gate", conclusion="success")
        self.assertEqual(classify_pages(pages, "v1", HEAD, ["quality-gate"])["verdict"], "OPEN")

    def test_mixed_pages_fail_closed(self):
        for pages in ([page(1, total=2)] * 2, [page(1, total=2), page(2)], [page(1, total=0)]):
            with self.assertRaises(ValueError):
                classify_pages(pages, "v1", HEAD)
        with self.assertRaises(ValueError):
            classify_pages([page(1)], "v1", "b" * 40)

    def test_pending_skipped_failure_and_cancellation(self):
        for conclusion, verdict in ((None, "PENDING"), ("skipped", "OPEN"), ("neutral", "OPEN"),
                                    ("failure", "FAIL"), ("timed_out", "FAIL"), ("cancelled", "CANCELLED")):
            result = classify_pages([page(1, conclusion)], "v1", HEAD)
            self.assertEqual(result["verdict"], verdict)
        old = dict(base="v1", check_runs_total=1, combined_state="success")
        self.assertEqual(classify(dict(old, cancelled_count=1))["verdict"], "CANCELLED")
        self.assertEqual(classify(dict(old, skipped_count=1))["verdict"], "OPEN")
