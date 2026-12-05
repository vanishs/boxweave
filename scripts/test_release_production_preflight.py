"""Focused regression for the production credential preflight."""
import unittest
from unittest.mock import Mock, patch

import release_production_preflight as preflight


class ProductionPreflightTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "PREFLIGHT_STAGE": "preparation",
            "GITHUB_REPOSITORY": "vanishs/boxweave",
            "GITHUB_REF": "refs/heads/v1",
            "GITHUB_REF_PROTECTED": "true",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_SHA": "a" * 40,
            "BOXWEAVE_RELEASE_ROUTE": "paused",
            **{"BOXWEAVE_RELEASE_" + s.upper() + "_ENABLED": "false" for s in preflight.STAGES},
        }
        self.http = Mock()
        self.http.get.side_effect = lambda path: (
            [] if path == "pulls" else {"sha": preflight.INITIAL_SHA, "size": len(preflight.INITIAL)})
        self.api = Mock()
        self.api.protected_head.return_value = self.env["GITHUB_SHA"]
        self.store = Mock()
        self.store.read.return_value = ("b" * 40, {"format": 1, "intents": {}})
        self.addCleanup(patch.stopall)
        patch.object(preflight, "GithubIntentAPI", return_value=self.api).start()
        patch.object(preflight, "RemoteStore", return_value=self.store).start()

    def test_each_stage(self):
        for stage in preflight.STAGES:
            with self.subTest(stage=stage):
                self.env["PREFLIGHT_STAGE"] = stage
                self.http.reset_mock()
                self.api.reset_mock()
                result = preflight.inspect(self.env, self.http)
                self.assertEqual(result["stage"], stage)
                self.assertEqual(result["ref_mutations"], 0)
                self.http.verify_installation_scope.assert_called_once()
                self.http.require_write_access.assert_called_once()
                self.http.post.assert_not_called()
                self.http.patch.assert_not_called()
                self.http.put.assert_not_called()
                if stage == "publication":
                    self.api.check_runs.assert_not_called()
                else:
                    self.api.check_runs.assert_called_once_with(self.env["GITHUB_SHA"])

    def test_unsafe_context_rejected_before_access(self):
        for key, value in (
            ("GITHUB_REPOSITORY", "vanishs/boxweave-release-lab"),
            ("GITHUB_REF", "refs/heads/topic"),
            ("GITHUB_REF_PROTECTED", "false"),
            ("GITHUB_EVENT_NAME", "pull_request"),
            ("PREFLIGHT_STAGE", "invalid"),
            ("BOXWEAVE_RELEASE_ROUTE", "unified"),
            ("BOXWEAVE_RELEASE_ROUTE", "legacy"),
            ("BOXWEAVE_RELEASE_PUBLICATION_ENABLED", "true"),
        ):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    preflight.inspect({**self.env, key: value}, self.http)
        self.http.verify_installation_scope.assert_not_called()
        self.http.require_write_access.assert_not_called()

    def test_missing_initial_blob_blocks_write_probe(self):
        self.http.get.return_value = {}
        self.http.get.side_effect = None
        with self.assertRaises(ValueError):
            preflight.inspect(self.env, self.http)
        self.http.require_write_access.assert_not_called()

    def test_concurrent_change_not_pass(self):
        self.store.read.side_effect = [
            ("b" * 40, {"format": 1, "intents": {}}),
            ("c" * 40, {"format": 1, "intents": {}}),
        ]
        with self.assertRaises(ValueError):
            preflight.inspect(self.env, self.http)

    def test_stale_head_blocks_access(self):
        self.api.protected_head.return_value = "c" * 40
        with self.assertRaises(ValueError):
            preflight.inspect(self.env, self.http)
        self.http.require_write_access.assert_not_called()


if __name__ == "__main__":
    unittest.main()
