import os
import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock, patch

import release_prepare as p
import release_intent as intent
from release_intent_remote_store import RemoteStore
from test_release_intent_remote_store import GitFixture
from test_release_intent import A, C, Api, plan, good_check


class PreparationTests(unittest.TestCase):
    def test_context_exact(self):
        env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_REPOSITORY": "vanishs/boxweave", "GITHUB_REF": "refs/heads/v1",
               "GITHUB_REF_PROTECTED": "true", "GITHUB_SHA": A,
               "GITHUB_RUN_ID": "123", "GITHUB_ACTOR": "fixture"}
        with patch.object(p.planner, "run_git", return_value=A):
            self.assertEqual(p.workflow_context(env, Path(".")), (A, 123, "fixture"))
            for key in ("GITHUB_REF", "GITHUB_EVENT_NAME", "GITHUB_REF_PROTECTED"):
                with self.assertRaises(ValueError):
                    p.workflow_context({**env, key: "bad"}, Path("."))

    def test_prepare_main_dispatch_and_resume(self):
        # Exercise the actual CLI entrypoint and original-intent lookup, not
        # only prepare(): a local capture variable previously shadowed original().
        key = "a" * 64
        pinned = {"source": C}
        for channel, resume_id in (("stable", ""), ("rc", ""),
                                   ("stable", key), ("rc", key)):
            with self.subTest(channel=channel, resume=bool(resume_id)), TemporaryDirectory() as tmp:
                root = Path(tmp)
                bundle = root / "capture.json"
                env = {
                    "GITHUB_ACTIONS": "true",
                    "GITHUB_EVENT_NAME": "workflow_dispatch",
                    "GITHUB_REPOSITORY": "vanishs/boxweave",
                    "GITHUB_REF": "refs/heads/v1",
                    "GITHUB_REF_PROTECTED": "true",
                    "GITHUB_SHA": A,
                    "GITHUB_RUN_ID": "123",
                    "GITHUB_ACTOR": "fixture",
                    "GITHUB_WORKFLOW_REF": "vanishs/boxweave/.github/workflows/v1-release-orchestration.yml@refs/heads/v1",
                    "GITHUB_JOB": "prepare",
                    "BOXWEAVE_RELEASE_ROUTE": "unified",
                    "BOXWEAVE_RELEASE_PREPARATION_ENABLED": "true",
                    "GITHUB_OUTPUT": str(root / "output"),
                }
                if not resume_id:
                    captured={"format":1,"run_id":123,"source":A,"channel":channel}
                    if channel=="rc":
                        captured["rc_origin"]=pinned
                    bundle.write_text(json.dumps(captured), encoding="utf-8")
                rows = {}
                if resume_id:
                    rows[key] = {"intent_id": key, "run_id": 1, "state": "SOURCE_READY",
                                 "plan": {"rc_origin": pinned if channel == "rc" else None}}
                store = Mock()
                store.read.return_value = (None, {"intents": rows})
                argv = ["release_prepare.py", "prepare", "--root", str(root),
                        "--channel", channel, "--resume", resume_id, "--bundle", str(bundle)]
                with patch.dict(os.environ, env, clear=True), \
                     patch("sys.argv", argv), \
                     patch.object(p.planner, "run_git", return_value=A), \
                     patch.object(p, "Transport") as transport, \
                     patch.object(p, "RemoteStore", return_value=store), \
                     patch.object(p, "GithubIntentAPI"), \
                     patch.object(p.planner, "Github") as inventory, \
                     patch("release_rc_source.select_dispatch_origin", return_value=pinned) as select, \
                     patch("release_rc_source.ensure_retained") as retain, \
                     patch("ci_candidate_build.source_contract") as contract, \
                     patch.object(p, "prepare", return_value={"state": "NO_RELEASE"}) as prepare:
                    self.assertEqual(p.main(), 0)
                transport.return_value.require_write_access.assert_called_once_with()
                store.read.assert_called_once_with()
                prepare.assert_called_once()
                args, kwargs = prepare.call_args
                self.assertEqual(args[:6], (root, A, 123, "fixture", channel, store))
                self.assertIs(args[7], inventory.return_value)
                self.assertEqual(args[8:], (None if resume_id else captured, resume_id))
                if resume_id:
                    contract.assert_not_called()
                else:
                    contract.assert_called_once_with(root,C if channel=="rc" else A)
                self.assertTrue(kwargs["journal_aware"])
                if channel == "rc" and not resume_id:
                    select.assert_called_once_with(inventory.return_value, root, A, "", "")
                    self.assertEqual(kwargs["rc_origin"], pinned)
                else:
                    select.assert_not_called()
                    self.assertIsNone(kwargs["rc_origin"])
                if channel == "rc" and resume_id:
                    retain.assert_called_once_with(root, pinned)
                else:
                    retain.assert_not_called()
                self.assertEqual((root / "output").read_text(encoding="utf-8"), "state=NO_RELEASE\n")

    def test_bundle_never_trusts_audit(self):
        bundle = {"format": 1, "source": A, "run_id": 1, "channel": "stable",
                  "captures": {A: {"source": A}}, "audit": {"status": "proposed"}}
        with patch.object(p.planner, "plan", return_value={"status": "review"}) as planner:
            self.assertEqual(p.plan_from_bundle(Path("."), A, 1, "stable", bundle, Mock(), []),
                             {"status": "review"})
            self.assertEqual(planner.call_args.kwargs["capture_source"](Path("."), A), {"source": A})
            with self.assertRaisesRegex(ValueError, "baseline differs"):
                planner.call_args.kwargs["capture_source"](Path("."), C)
            with self.assertRaises(ValueError):
                p.plan_from_bundle(Path("."), A, 2, "stable", bundle, Mock(), [])

    def test_original_resume_and_no_duplicate_effect(self):
        g, api = GitFixture(), Api()
        store = RemoteStore(g)
        with patch.object(p, "plan_from_bundle", return_value=plan()):
            result = p.prepare(Path("."), A, 1, "fixture", "stable", store, api, Mock(), {},
                               wait_seconds=0)
        self.assertEqual(result["state"], "PR_READY")
        key = result["intent_id"]
        with self.assertRaisesRegex(ValueError, "another intent"):
            p.original(store, 2, "", "stable")
        api.checks = [good_check()]
        api.fail_after = "merge"
        with self.assertRaises(ConnectionError):
            p.prepare(Path("."), A, 1, "fixture", "stable", RemoteStore(g), api, Mock(),
                      wait_seconds=0)
        result = p.prepare(Path("."), C, 2, "fixture", "stable", RemoteStore(g), api, Mock(),
                           resume_id=key, wait_seconds=0)
        self.assertEqual(result["state"], "SOURCE_READY")
        self.assertEqual(result["prepared_source"], C)
        self.assertEqual(api.calls, ["branch", "pr", "merge"])

    def test_pending_handoff_then_fresh_resume(self):
        store, api = RemoteStore(GitFixture()), Api()
        with patch.object(p, "plan_from_bundle", return_value=plan()):
            result = p.prepare(Path("."), A, 1, "fixture", "stable", store, api, Mock(), {},
                               wait_seconds=0)
        self.assertEqual(result["state"], "PR_READY")
        self.assertEqual(result["wait_observation"]["quality_gate"], "waiting")
        self.assertEqual(p.preparation_exit_code(result["state"]), 0)
        self.assertIsNone(result["prepared_source"])
        original = store.get(result["intent_id"])
        self.assertNotIn("candidate_build", original)
        self.assertEqual(api.calls, ["branch", "pr"])
        with self.assertRaisesRegex(ValueError, "another intent"):
            p.prepare(Path("."), A, 2, "fixture", "stable", store, api, Mock(), {},
                      wait_seconds=0)
        api.checks = [good_check()]
        result2 = p.prepare(Path("."), A, 3, "fixture", "stable", store, api, Mock(),
                            resume_id=result["intent_id"], wait_seconds=0)
        self.assertEqual(result2["intent_id"], result["intent_id"])
        self.assertEqual(result2["state"], "SOURCE_READY")
        self.assertEqual(api.calls, ["branch", "pr", "merge"])

    def test_merge_pending_handoff_preserves_original(self):
        store, api = RemoteStore(GitFixture()), Api()
        with patch.object(p, "plan_from_bundle", return_value=plan()):
            result = p.prepare(Path("."), A, 1, "fixture", "stable", store, api, Mock(), {},
                               wait_seconds=0)
        key = result["intent_id"]
        api.checks = [good_check()]
        row = intent.advance(store, api, store.get(key))
        self.assertEqual(row["state"], "MERGE_PENDING")
        api.pr["merge_state"] = "unstable"
        waiting = p.prepare(Path("."), A, 2, "fixture", "stable", store, api, Mock(),
                            resume_id=key, wait_seconds=0)
        self.assertEqual(waiting["state"], "MERGE_PENDING")
        self.assertEqual(waiting["wait_observation"]["merge_state"], "unstable")
        self.assertEqual(api.calls, ["branch", "pr"])
        self.assertNotIn("candidate_build", store.get(key))
        api.pr["merge_state"] = "clean"
        ready = p.prepare(Path("."), A, 3, "fixture", "stable", store, api, Mock(),
                          resume_id=key, wait_seconds=0)
        self.assertEqual(ready["state"], "SOURCE_READY")
        self.assertEqual(ready["intent_id"], key)
        self.assertEqual(api.calls, ["branch", "pr", "merge"])

    def test_delayed_success_within_budget(self):
        store, api = RemoteStore(GitFixture()), Api()
        clock = [0]
        def sleep(seconds):
            clock[0] += seconds
            if clock[0] >= 60:
                api.checks = [good_check()]
        with patch.object(p, "plan_from_bundle", return_value=plan()), \
             patch.object(p.time, "monotonic", side_effect=lambda: clock[0]), \
             patch.object(p.time, "sleep", side_effect=sleep):
            result = p.prepare(Path("."), A, 1, "fixture", "stable", store, api, Mock(), {},
                               wait_seconds=90)
        self.assertEqual(clock[0], 60)
        self.assertEqual(result["state"], "SOURCE_READY")
        self.assertEqual(api.calls, ["branch", "pr", "merge"])

    def test_exit_status_separates_pending_from_failure(self):
        for state in ("PR_READY", "MERGE_PENDING", "SOURCE_READY", "NO_RELEASE"):
            self.assertEqual(p.preparation_exit_code(state), 0)
        for state in ("BLOCKED", "REVIEW", "PLANNED", "PUBLISHING", "RETIRED", "unknown"):
            self.assertEqual(p.preparation_exit_code(state), 2)

    def test_no_release_and_review(self):
        for outcome in ("review", "no_release"):
            with patch.object(p, "plan_from_bundle", return_value={"status": outcome,
                              "inventory_scope": "authenticated", "candidate_source": A}):
                result = p.prepare(Path("."), A, 1, "fixture", "stable", RemoteStore(GitFixture()),
                                   Api(), Mock(), {}, wait_seconds=0)
            self.assertEqual(result["state"], outcome.upper())

    def test_stale_ready_no_handoff(self):
        g, api = GitFixture(), Api()
        store = RemoteStore(g)
        row = intent.admit(store, plan(change=False), run_id=1, actor="fixture")
        intent.advance(store, api, row)
        api.head = C
        with patch("release_controller_recovery.independent_advance",side_effect=ValueError("unreviewed controller delta")) as check:
            with self.assertRaisesRegex(ValueError, "unreviewed controller delta"):
                p.prepare(Path("."), A, 1, "fixture", "stable", store, api, Mock(), wait_seconds=0)
            check.assert_called_once_with(Path("."), A, C)
        with patch("release_controller_recovery.independent_advance") as check:
            result=p.prepare(Path("."), A, 1, "fixture", "stable", store, api, Mock(), wait_seconds=0)
            self.assertEqual(result["prepared_source"],A)
            check.assert_called_once_with(Path("."),A,C)


if __name__ == "__main__":
    unittest.main()
