"""Operator status must never confer authorization or retry a mutation."""
import json
from pathlib import Path
import tempfile
import unittest

import release_status as s
import release_plan as plan
from release_intent_http import RequestFailed
from release_publication_http import HttpFailure
import release_prepare as prep
import release_intent as i
from release_intent_remote_store import RemoteStore
from test_release_intent import plan as fixture_plan,Api
from test_release_intent_remote_store import GitFixture

class StatusTests(unittest.TestCase):
    def test_error_categories_keep_unknown_writes_and_403_distinct(self):
        for exc,status in (
            (HttpFailure("GET",429),"RATE_LIMITED"),
            (RequestFailed("GET",403,rate_limited=True),"RATE_LIMITED"),
            (plan.PlannerReadFailure("Actions metadata",403),"READ_UNAVAILABLE"),
            (HttpFailure("POST",429),"EFFECT_UNCERTAIN"),
            (HttpFailure("PATCH",403),"EFFECT_UNCERTAIN"),
            (HttpFailure("GET",401),"AUTHORIZATION_REJECTED"),
            (RuntimeError("GitHub PATCH transport outcome unverified"),"EFFECT_UNCERTAIN"),
            (ValueError("approval does not bind original intent"),"AUTHORIZATION_REJECTED"),
            (ValueError("original artifact expired"),"ORIGINAL_EVIDENCE_UNAVAILABLE"),
            (ValueError("incomplete Actions inventory"),"READ_UNAVAILABLE"),
            (ValueError("foreign pre-existing tag or release; do not adopt"),"CONFLICT")):
            with self.subTest(exc=exc):
                self.assertEqual(s.failure(exc,"publication",{})["status"],status)

    def test_rc_lineage_and_quota_failures_have_actionable_safe_reasons(self):
        for message,expected,reason in (
            ("pinned RC source is missing or outside verified v1 lineage","VALIDATION_FAILED","ancestry"),
            ("capture RC origin mismatch","VALIDATION_FAILED","original capture"),
            ("requested RC source changed","VALIDATION_FAILED","expected commit"),
            ("public verification quota unavailable","RATE_LIMITED","preflight")):
            result=s.failure(ValueError(message),"prepare",{})
            self.assertEqual(result["status"],expected)
            self.assertIn(reason,result["reason"])

    def test_post_effect_pending_and_redacted_conflict(self):
        from release_publication import ObservationPending
        result=s.failure(ObservationPending("draft creation readback pending"),"publication",{})
        self.assertEqual(result["status"],"EFFECT_UNCERTAIN")
        result=s.failure(ValueError("remote asset bytes mismatch: fixture-secret"),"publication",{})
        self.assertEqual(result["status"],"CONFLICT")
        self.assertNotIn("fixture-secret",json.dumps(result))

    def test_preparation_readback_and_conflict_have_distinct_diagnostics(self):
        for message in ("version branch readback pending","version PR readback pending",
                        "version merge PR readback pending","version merge head readback pending",
                        "metadata branch readback pending","metadata PR readback pending",
                        "metadata merge PR readback pending","metadata merge head readback pending",
                        "metadata public files readback pending","journal ref readback pending"):
            with self.subTest(message=message):
                result=s.failure(i.ObservationPending(message),"prepare",{})
                self.assertEqual(result["status"],"EFFECT_UNCERTAIN")
                self.assertIn("original",result["next_action"])
        result=s.failure(ValueError("branch contains unexpected changes"),"prepare",{})
        self.assertEqual(result["status"],"CONFLICT")
        self.assertIn("VERSION-only",result["reason"])

    def test_no_credential_or_untrusted_comment_in_output(self):
        secret="fixture-not-for-output"
        env={"BW_PUBLICATION_RESUME":"a"*64,"GH_TOKEN":secret,"GITHUB_RUN_ID":"42",
             "BW_BUILD_CLAIM":secret}
        result=s.failure(ValueError(secret),"publication",env)
        self.assertNotIn(secret,json.dumps(result))
        self.assertEqual(result["intent_id"],"a"*64)
        self.assertEqual(result["run_id"],42)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"summary.md"
            s.write_summary(result,{**env,"GITHUB_STEP_SUMMARY":str(target)})
            self.assertIn("a"*64,target.read_text())
            self.assertNotIn(secret,target.read_text())

    def test_pending_intent_identity_and_no_mutation(self):
        store=RemoteStore(GitFixture())
        row=i.admit(store,fixture_plan(change=False),run_id=11,actor="fixture")
        row=i.advance(store,Api(),row)
        with self.assertRaises(s.PendingIntent) as ctx:
            prep.original(store,42,None,"stable")
        result=s.failure(ctx.exception,"prepare",{})
        self.assertEqual(result["status"],"ORIGINAL_INTENT_PENDING")
        self.assertEqual(result["pending_intents"][0]["intent_id"],row["intent_id"])
        self.assertEqual(store.get(row["intent_id"]),row)

    def test_preparation_summary_distinguishes_review_no_release_pending(self):
        for state,status in (("REVIEW","VERSION_REVIEW_REQUIRED"),("NO_RELEASE","NO_RELEASE"),
                             ("PR_READY","PREPARATION_PENDING"),("MERGE_PENDING","PREPARATION_PENDING"),
                             ("BLOCKED","VALIDATION_FAILED"),("SOURCE_READY","SOURCE_PREPARED"),
                             ("unknown","VALIDATION_FAILED")):
            result=s.prepared({"state":state,"intent_id":"b"*64},{})
            self.assertEqual(result["status"],status)
            self.assertEqual(result["intent_id"],"b"*64)

    def test_pre_native_failure_reports_configuration_and_original_identity(self):
        result=s.failure(ValueError("native publication requires required reviewers"),
                         "pre-native-publication-preflight",{"BW_INTENT_ID":"a"*64})
        self.assertEqual(result["status"],"AUTHORIZATION_REJECTED")
        self.assertEqual(result["intent_id"],"a"*64)
        self.assertIn("required-reviewer",result["reason"])
        self.assertIn("resume the original intent",result["next_action"])

    def test_pending_summary_names_exact_continuation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"summary.md"
            report=s.prepared({"state":"PR_READY","intent_id":"b"*64,"tag":"v1.3.0",
                               "channel":"stable","version_pr":270,
                               "wait_observation":{"quality_gate":"passed","mergeable":True,
                                                   "merge_state":"blocked"}},
                              {"GITHUB_STEP_SUMMARY":str(path)})
            summary=path.read_text()
            self.assertEqual(report["status"],"PREPARATION_PENDING")
            self.assertIn("No candidate build or publication",summary)
            self.assertIn("resume",summary)
            self.assertIn("merge_state=blocked",summary)
            self.assertIn("Version PR",summary)
            self.assertIn("stable",summary)

if __name__=="__main__":unittest.main()
