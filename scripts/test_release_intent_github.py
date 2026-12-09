import base64
import unittest
from unittest.mock import Mock

from release_intent_github import GithubIntentAPI
from test_release_intent import A, B, C

D, E, F = "d"*40, "e"*40, "f"*40
KEY = "1"*64
BRANCH = "release-intent/"+KEY


def tree(sha, version_blob, other=C):
    return {"sha": sha, "truncated": False, "tree": [
        {"path": "VERSION", "mode": "100644", "type": "blob", "sha": version_blob},
        {"path": "internal", "mode": "040000", "type": "tree", "sha": other}]}


class GithubTests(unittest.TestCase):
    def setUp(self):
        self.http = Mock()
        self.api = GithubIntentAPI(self.http)
        self.data = {
            "branches/v1": {"name": "v1", "protected": True, "commit": {"sha": A}},
            "git/commits/"+A: {"sha": A, "tree": {"sha": D}},
            "git/commits/"+B: {"sha": B, "tree": {"sha": E}, "parents": [{"sha": A}]},
            "git/trees/"+D: tree(D, A),
            "git/trees/"+E: tree(E, F),
            "git/blobs/"+F: {"sha": F, "encoding": "base64", "size": 6,
                             "content": base64.b64encode(b"1.0.1\n").decode()},
        }
        self.http.get.side_effect = lambda path: self.data[path]
        self.http.pages.return_value = []

    def test_exact_tree_and_version(self):
        self.assertTrue(self.api.verify_version_commit(A, B, "1.0.1"))
        self.data["git/trees/"+E] = tree(E, F, other=B)
        # Same SHA is immutable in a real repository. A new invocation
        # must read and reject the incompatible fixture independently.
        self.assertFalse(GithubIntentAPI(self.http).verify_version_commit(A, B, "1.0.1"))

    def test_wait_reads_reuse_only_immutable_objects(self):
        from release_intent import check_quality
        self.data["pulls/42"] = {"number": 42, "body": "BoxWeave release intent: "+KEY,
            "head": {"ref": BRANCH, "sha": B, "repo": {"full_name": "vanishs/boxweave"}},
            "base": {"ref": "v1", "sha": A, "repo": {"full_name": "vanishs/boxweave"}},
            "state": "open", "merged": False, "mergeable": True, "mergeable_state": "blocked"}
        suite = {"id": 11, "head_sha": B, "app": {"id": 15368}}
        checks = [{"id": 12, "head_sha": B, "name": "quality-gate",
                   "app": {"id": 15368}, "check_suite": {"id": 11},
                   "status": "in_progress", "conclusion": None}]
        def pages(path, **query):
            if path == "pulls":
                return [{"number": 42}]
            if path.endswith("/check-suites"):
                return [suite]
            if path.endswith("/check-runs"):
                return checks
            self.fail(path)
        self.http.pages.side_effect = pages
        for n in range(10):
            self.assertEqual(self.api.protected_head(), A)
            self.assertTrue(self.api.verify_version_commit(A, B, "1.0.1"))
            self.assertEqual(self.api.read_pr(BRANCH)["merge_state"], "blocked")
            self.assertEqual(check_quality(self.api.check_runs(B), B), "waiting")
        # Baseline per observation: 7 object GETs, protected head, PR
        # inventory + PR GET, and 3 complete check-inventory calls.
        # After first observation: only protected head, PR and 3 check reads.
        self.assertEqual(self.http.get.call_count, 25)
        self.assertEqual(self.http.pages.call_count, 31)
        self.assertLessEqual(self.http.get.call_count+self.http.pages.call_count, 130/2)
        print("P1_WAIT_FIXTURE: 10 observations; baseline=130, optimized=56 logical reads")
        # Copies cannot poison the cached content-addressed facts.
        self.api.tree(E).pop("VERSION")
        self.api.commit(B)["tree"]["sha"] = A
        self.assertTrue(self.api.verify_version_commit(A, B, "1.0.1"))
        # Current PR, branch and check observations cannot be cached.
        self.data["pulls/42"]["mergeable_state"] = "clean"
        checks[0].update(status="completed", conclusion="success")
        self.assertEqual(self.api.read_pr(BRANCH)["merge_state"], "clean")
        self.assertEqual(check_quality(self.api.check_runs(B), B), "passed")
        self.data["branches/v1"]["commit"]["sha"] = C
        self.assertEqual(self.api.protected_head(), C)
        self.data["pulls/42"]["head"]["ref"] = "foreign"
        with self.assertRaises(ValueError):
            self.api.read_pr(BRANCH)

    def test_invalid_git_objects_and_absent_pr_are_not_cached(self):
        self.data["git/trees/"+D]["truncated"] = True
        with self.assertRaises(ValueError):
            self.api.tree(D)
        self.data["git/trees/"+D]["truncated"] = False
        self.assertIn("VERSION", self.api.tree(D))
        self.assertIsNone(self.api.read_pr(BRANCH))
        self.http.pages.return_value = [{"number": 42}]
        self.data["pulls/42"] = {"number": 42, "body": "BoxWeave release intent: "+KEY,
            "head": {"ref": BRANCH, "sha": B, "repo": {"full_name": "vanishs/boxweave"}},
            "base": {"ref": "v1", "sha": A, "repo": {"full_name": "vanishs/boxweave"}},
            "state": "open", "merged": False}
        self.assertEqual(self.api.read_pr(BRANCH)["number"], 42)

    def test_create_branch_only_version(self):
        self.http.post.side_effect = [{"sha": F}, {"sha": E}, {"sha": B}, {}]
        self.api.create_version_branch(BRANCH, A, "1.0.1")
        calls = self.http.post.call_args_list
        self.assertEqual(calls[1].args[1]["tree"], [
            {"path": "VERSION", "mode": "100644", "type": "blob", "sha": F}])
        self.assertEqual(calls[-1].args, ("git/refs", {"ref": "refs/heads/"+BRANCH, "sha": B}))

    def test_protection_and_tree_truncation(self):
        self.data["branches/v1"]["protected"] = False
        with self.assertRaises(ValueError):
            self.api.protected_head()
        self.data["git/trees/"+D]["truncated"] = True
        with self.assertRaises(ValueError):
            self.api.verify_version_commit(A, B, "1.0.1")

    def test_merge_expected_head(self):
        self.api.merge_pr(42, expected_head=B)
        self.http.put.assert_called_once_with("pulls/42/merge", {"sha": B, "merge_method": "merge"})

    def test_pr_exact_marker(self):
        self.http.pages.return_value = [{"number": 42}]
        self.data["pulls/42"] = {"number": 42, "body": "BoxWeave release intent: "+KEY,
            "head": {"ref": BRANCH, "sha": B, "repo": {"full_name": "vanishs/boxweave"}},
            "base": {"ref": "v1", "sha": A, "repo": {"full_name": "vanishs/boxweave"}},
            "state": "open", "merged": False, "mergeable": True, "mergeable_state": "clean"}
        self.assertEqual(self.api.read_pr(BRANCH)["intent_id"], KEY)
        self.data["pulls/42"]["body"] = "other"
        with self.assertRaises(ValueError):
            self.api.read_pr(BRANCH)

    def test_create_pr_with_exact_branch(self):
        self.http.pages.side_effect = [[{"ref": "refs/heads/"+BRANCH, "object": {"type": "commit", "sha": B}}], []]
        self.api.create_pr(BRANCH, B, KEY)
        self.http.post.assert_called_once()
        self.assertEqual(self.http.post.call_args.args[1]["base"], "v1")
        self.assertFalse(self.http.post.call_args.args[1]["draft"])

    def test_conflicting_or_foreign_branch(self):
        with self.assertRaises(ValueError):
            self.api.create_version_branch("v1", A, "1.0.1")
        self.http.pages.side_effect = [[{"ref": "refs/heads/"+BRANCH, "object": {"type": "commit", "sha": B}}], []]
        with self.assertRaises(ValueError):
            self.api.create_version_branch(BRANCH, A, "1.0.1")
        self.http.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
