"""Actual HTTP adapter contracts and protected publication entrypoint tests.

All writes use in-memory responses; no real GitHub credential or effects.
"""
from datetime import datetime,timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import urllib.error

import release_candidate as c
import release_publication_http as h
import release_publish_prepared as entry
import release_version_plan as policy


def response(value):
    return io.BytesIO(json.dumps(value).encode())


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.http=h.HTTP("fixture-token")
        self.http.opener=Mock()

    def test_public_metadata_and_assets_no_token(self):
        self.http.opener.open.return_value=response({"id":42})
        self.assertEqual(self.http.json("releases/latest",public=True),{"id":42})
        req=self.http.opener.open.call_args.args[0]
        self.assertIsNone(req.get_header("Authorization"))
        self.http.opener.open.return_value=io.BytesIO(b"bytes")
        self.assertEqual(self.http.public_asset("v1.0.0","release.json"),b"bytes")
        req=self.http.opener.open.call_args.args[0]
        self.assertIsNone(req.get_header("Authorization"))

    def test_private_asset_redirect_strips_token(self):
        error=urllib.error.HTTPError("https://api.github.com",302,"redirect",
            {"Location":"https://release-assets.githubusercontent.com/signed?fixture=1"},None)
        self.http.opener.open.side_effect=[error,io.BytesIO(b"asset")]
        self.assertEqual(self.http.asset(123,100),b"asset")
        a,b=self.http.opener.open.call_args_list
        self.assertEqual(a.args[0].get_header("Authorization"),"Bearer fixture-token")
        self.assertIsNone(b.args[0].get_header("Authorization"))
        self.assertIsNone(b.args[0].get_header("X-github-api-version"))

    def test_redirect_rejects_foreign_and_mutation_never_retries(self):
        for method,path in (("POST","releases"),("PATCH","releases/42"),("DELETE","releases/assets/3")):
            self.http.opener.reset_mock()
            self.http.opener.open.side_effect=urllib.error.HTTPError("https://api.github.com",302,"redirect",
                {"Location":"https://release-assets.githubusercontent.com/signed"},None)
            with self.assertRaises(h.HttpFailure):
                self.http.json(path,method,{})
            self.assertEqual(self.http.opener.open.call_count,1)
        self.http.opener.open.side_effect=urllib.error.HTTPError("https://api.github.com",302,"redirect",
            {"Location":"https://example.invalid/signed"},None)
        with self.assertRaisesRegex(ValueError,"unexpected asset download redirect"):
            self.http.asset(1,100)

    def test_write_502_and_read_403_are_not_absence(self):
        for method,path,status in (("POST","releases",502),("GET","git/matching-refs/tags/v1.0.0",403)):
            self.http.opener.reset_mock()
            self.http.opener.open.side_effect=urllib.error.HTTPError("https://api.github.com",status,"failure",{},None)
            with self.assertRaisesRegex(h.HttpFailure,str(status)):
                self.http.json(path,method)
            self.assertEqual(self.http.opener.open.call_count,1)

    def test_confirmed_read_throttle_preserves_anonymous_context(self):
        error=urllib.error.HTTPError("https://api.github.com",403,"limit",
            {"Retry-After":"2","X-RateLimit-Remaining":"0"},None)
        self.http.opener.open.side_effect=[error,response({"id":42})]
        with patch.object(h.time,"sleep") as wait:
            self.assertEqual(self.http.json("",public=True),{"id":42})
        wait.assert_called_once_with(2)
        self.assertEqual(self.http.opener.open.call_count,2)
        for call in self.http.opener.open.call_args_list:
            self.assertIsNone(call.args[0].get_header("Authorization"))

    def test_transient_read_retries_and_writes_remain_single_attempt(self):
        for failure in (urllib.error.HTTPError("https://api.github.com",503,"unavailable",{},None),
                        TimeoutError("fixture")):
            self.http.opener.reset_mock()
            self.http.opener.open.side_effect=[failure,response({"id":42})]
            with patch.object(h.time,"sleep") as wait:
                self.assertEqual(self.http.json("releases/latest"),{"id":42})
                wait.assert_called_once_with(1)
            self.assertEqual(self.http.opener.open.call_count,2)
        self.http.opener.reset_mock()
        self.http.opener.open.side_effect=TimeoutError("fixture")
        with patch.object(h.time,"sleep") as wait:
            with self.assertRaises(RuntimeError):
                self.http.json("releases","POST",{})
            wait.assert_not_called()
        self.http.opener.open.assert_called_once()

    def test_long_limit_and_mutation_are_not_retried(self):
        for method,delay in (("GET","3600"),("POST","1")):
            self.http.opener.reset_mock()
            self.http.opener.open.side_effect=urllib.error.HTTPError(
                "https://api.github.com",403,"limit",{"Retry-After":delay},None)
            with patch.object(h.time,"sleep") as wait:
                with self.assertRaises(h.HttpFailure):
                    self.http.json("releases",method)
                wait.assert_not_called()
            self.assertEqual(self.http.opener.open.call_count,1)

    def test_no_foreign_endpoint_or_public_mutation(self):
        for path,method,public in (("../other","GET",False),("git/refs/heads/v1","PATCH",False),
                                   ("releases","POST",True),("releases/42","DELETE",False)):
            with self.assertRaises(ValueError):
                self.http.json(path,method,public=public)
        self.http.opener.open.assert_not_called()

    def test_upload_exact_id_and_raw_bytes(self):
        self.http.opener.open.return_value=response({"id":44})
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"release.json"
            path.write_bytes(b"fixture")
            self.assertEqual(self.http.upload(42,path,7),{"id":44})
        req=self.http.opener.open.call_args.args[0]
        self.assertEqual(req.full_url,"https://uploads.github.com/repos/vanishs/boxweave/releases/42/assets?name=release.json")
        self.assertEqual(req.data,b"fixture")
        self.assertEqual(req.get_method(),"POST")


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.api=Mock()
        self.approval={"fixture":True}
        self.p=h.Publisher(self.api,self.approval,Mock())
        self.api.json.return_value={"id":c.REPO_ID,"full_name":h.REPO,"permissions":{"push":True}}
        self.source="a"*40

    def test_tag_prefix_not_exact_and_annotated_ref(self):
        self.api.pages.return_value=[{"ref":"refs/tags/v1.0.0-rc.1","object":{"type":"commit","sha":self.source}}]
        self.assertIsNone(self.p.read_tag("v1.0.0"))
        self.api.pages.return_value.append({"ref":"refs/tags/v1.0.0","object":{"type":"tag","sha":self.source}})
        with self.assertRaisesRegex(ValueError,"non-direct"):
            self.p.read_tag("v1.0.0")

    def test_authenticated_latest_no_public_read_or_fallback(self):
        self.api.json.return_value={"id":42,"draft":False,"prerelease":False}
        self.assertEqual(self.p.authenticated_latest_id(),42)
        self.api.json.assert_called_once_with("releases/latest")
        for invalid in ({"id":42,"draft":True,"prerelease":False},
                        {"id":42,"draft":False,"prerelease":True},
                        {"id":42}, {"id":0,"draft":False,"prerelease":False}):
            self.api.json.return_value=invalid
            with self.assertRaisesRegex(ValueError,"authenticated stable Latest"):
                self.p.authenticated_latest_id()
        self.api.json.reset_mock()
        self.api.json.side_effect=h.HttpFailure("GET",403,rate_limited=True)
        with self.assertRaises(h.HttpFailure):
            self.p.authenticated_latest_id()
        self.api.json.assert_called_once_with("releases/latest")

    def test_latest_verification_still_requires_anonymous_api(self):
        valid={"id":42,"draft":False,"prerelease":False}
        self.api.json.side_effect=[valid,valid]
        self.assertEqual(self.p.latest_id(),42)
        self.assertEqual([call.kwargs for call in self.api.json.call_args_list],[{},{"public":True}])
        self.api.json.reset_mock()
        self.api.json.side_effect=[valid,h.HttpFailure("GET",403,rate_limited=True)]
        with self.assertRaises(h.HttpFailure):
            self.p.latest_id()
        self.assertEqual(self.api.json.call_count,2)

    def test_latest_public_disagreement(self):
        self.api.json.side_effect=[{"id":1,"draft":False,"prerelease":False},{"id":2,"draft":False,"prerelease":False}]
        with self.assertRaisesRegex(ValueError,"Latest readback"):
            self.p.latest_id()

    def test_public_release_not_visible_is_not_a_write_or_permission_retry(self):
        self.api.json.side_effect=h.HttpFailure("GET",404)
        self.assertIsNone(self.p.public_release("v1.0.1"))
        self.api.json.assert_called_once_with("releases/tags/v1.0.1",public=True)
        self.api.json.reset_mock()
        self.api.json.side_effect=h.HttpFailure("GET",403)
        with self.assertRaises(h.HttpFailure):
            self.p.public_release("v1.0.1")
        self.api.json.assert_called_once_with("releases/tags/v1.0.1",public=True)

    def test_create_draft_channel_and_payload(self):
        self.p.protected_head=Mock(return_value=self.source)
        self.p.read_tag=Mock(return_value=self.source)
        self.p.find_release=Mock(return_value=None)
        self.p.create_draft("v1.0.0-rc.1",self.source,"notes",True)
        payload=self.api.json.call_args.args[2]
        self.assertTrue(payload["draft"])
        self.assertTrue(payload["prerelease"])
        self.assertEqual(payload["make_latest"],"false")
        with self.assertRaises(ValueError):
            self.p.create_draft("v1.0.0-rc.1",self.source,"notes",False)

    def test_delete_only_empty_starter(self):
        self.p.bind({"source":self.source},42)
        self.p.protected_head=Mock(return_value=self.source)
        self.p._draft=Mock(return_value={"release.json":{"id":33,"state":"uploaded","size":1}})
        with self.assertRaisesRegex(ValueError,"not an exact empty starter"):
            self.p.delete_starter(42,33)
        self.api.json.assert_not_called()
        self.p._draft.return_value={"release.json":{"id":33,"state":"starter","size":0}}
        self.p.delete_starter(42,33)
        self.api.json.assert_called_once_with("releases/assets/33","DELETE")

    def test_publish_only_draft_visibility_and_latest(self):
        self.p.protected_head=Mock(return_value=self.source)
        self.p.bind({"source":self.source,"prerelease":False,"files":{"x":{"size":1,"sha256":c.sha(b"x")}}},42)
        inv={"x":{"id":1,"name":"x","state":"uploaded","size":1}}
        self.p._draft=Mock(return_value=inv)
        self.p.asset_bytes=Mock(return_value=b"x")
        self.p.publish_draft(42,True)
        self.api.json.assert_called_once_with("releases/42","PATCH",{"draft":False,"make_latest":"true"})
        self.api.json.reset_mock()
        with self.assertRaises(ValueError):
            self.p.publish_draft(42,False)
        self.p._draft.side_effect=[inv,{}]
        with self.assertRaisesRegex(ValueError,"changed during"):
            self.p.publish_draft(42,True)
        self.api.json.assert_not_called()

    def test_pr_association_checks_actual_merge_identity(self):
        pr={"number":220,"merge_commit_sha":self.source,"merged_at":"2026-12-03"}
        self.api.pages.return_value=[pr,{"number":3,"merge_commit_sha":"b"*40}]
        self.api.json.return_value={**pr,"merged":True,"title":"actual",
                                    "base":{"ref":"v1","repo":{"full_name":h.REPO}}}
        with patch.object(h.subprocess,"run",return_value=Mock(returncode=0)),patch.object(h.policy,"git",return_value=self.source.encode()+b"\n"):
            self.assertEqual(h.verified_pr_delta(self.api,Path("."),"b"*40,self.source)[0]["number"],220)
            self.api.json.return_value["base"]["ref"]="foreign"
            with self.assertRaisesRegex(ValueError,"provenance mismatch"):
                h.verified_pr_delta(self.api,Path("."),"b"*40,self.source)


class EntryTests(unittest.TestCase):
    def test_protected_context(self):
        env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch",
             "GITHUB_REPOSITORY":"vanishs/boxweave","GITHUB_REF":"refs/heads/v1",
             "GITHUB_REF_PROTECTED":"true","GITHUB_WORKFLOW_REF":entry.WORKFLOW,
             "GITHUB_JOB":"publish-prepared","BOXWEAVE_RELEASE_ROUTE":"unified","BOXWEAVE_RELEASE_PUBLICATION_ENABLED":"true"}
        entry.context(env)
        for key in env:
            with self.assertRaises(ValueError):
                entry.context({**env,key:"false"})

    def test_legacy_environment_json_entrypoint_retired(self):
        self.assertFalse(hasattr(entry,"approval_from_env"))

    def test_exact_report_requires_original_crosswalk_before_archive(self):
        actions=Mock()
        actions.get.return_value={"total_count":0,"jobs":[]}
        with patch.object(entry.fetch,"acquire_prepared") as acquire:
            with self.assertRaisesRegex(ValueError,"crosswalk job not established"):
                entry.exact_report(actions,{},Path("."),Path("."),42,1,"a"*40)
            acquire.assert_not_called()


if __name__=="__main__":
    unittest.main()
