"""Actual HTTP adapter contracts and protected publication entrypoint tests.

All writes use in-memory responses; no real GitHub credential or effects.
"""
from datetime import datetime,timezone
import io
import json
import os
import subprocess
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

    def test_public_quota_preflight_waits_once_without_mint(self):
        from ci_read_metrics import Metrics
        client=h.HTTP(metrics=Metrics())
        client.public_core_quota=Mock(side_effect=[(0,1300),(60,6400)])
        with patch.object(h.time,"time",return_value=1000),patch.object(h.time,"sleep") as wait:
            h.wait_for_public_quota(client)
        wait.assert_called_once_with(302)
        self.assertEqual(client.public_core_quota.call_count,2)
        self.assertEqual(client.metrics.report()["rows"][0]["backoff_ms"],302000)
        self.assertEqual(h.PUBLIC_QUOTA_MINIMUM,2)
        for readings,expected_wait in (([(2,2800)],None),
                                       ([(1,10000)],None),
                                       ([(0,2800)],None),
                                       ([(0,1598),(1,6400)],600),
                                       ([(0,1300),(1,6400)],302)):
            client.public_core_quota=Mock(side_effect=readings)
            with patch.object(h.time,"time",return_value=1000),patch.object(h.time,"sleep") as wait:
                if readings[0][0]>=h.PUBLIC_QUOTA_MINIMUM:
                    h.wait_for_public_quota(client)
                else:
                    with self.assertRaisesRegex(ValueError,"public verification quota unavailable"):
                        h.wait_for_public_quota(client)
                if expected_wait is None:
                    wait.assert_not_called()
                else:
                    wait.assert_called_once_with(expected_wait)

    def test_quota_observation_fixed_anonymous_endpoint_and_header_precedence(self):
        from ci_read_metrics import Metrics
        client=h.HTTP(metrics=Metrics())
        client.opener=Mock()
        value={"resources":{"core":{"limit":60,"remaining":60,"reset":1234}}}
        reply=response(value)
        reply.headers={"X-RateLimit-Remaining":"0","X-RateLimit-Reset":"1300"}
        client.opener.open.return_value=reply
        self.assertEqual(client.public_core_quota(),(0,1300))
        req=client.opener.open.call_args.args[0]
        self.assertEqual(req.full_url,h.PUBLIC_QUOTA_URL)
        self.assertEqual(req.get_method(),"GET")
        self.assertIsNone(req.get_header("Authorization"))
        with self.assertRaisesRegex(ValueError,"without publication credential"):
            self.http.public_core_quota()
        self.http.opener.open.assert_not_called()
        for value in ({"resources":{}},{"resources":{"core":{"limit":60,"remaining":True,"reset":1234}}}):
            client.opener.open.return_value=response(value)
            with self.assertRaisesRegex(ValueError,"invalid public verification quota"):
                client.public_core_quota()

    def test_public_quota_endpoint_throttle_waits_for_reported_reset(self):
        from ci_read_metrics import Metrics
        client=h.HTTP(metrics=Metrics())
        client.opener=Mock()
        client.opener.open.side_effect=[
            urllib.error.HTTPError(h.PUBLIC_QUOTA_URL,403,"limit",
                                  {"X-RateLimit-Remaining":"0","X-RateLimit-Reset":"1300"},None),
            response({"resources":{"core":{"limit":60,"remaining":60,"reset":6400}}})]
        with patch.object(h.time,"time",return_value=1000),patch.object(h.time,"sleep") as wait:
            h.wait_for_public_quota(client)
        wait.assert_called_once_with(302)
        self.assertEqual(client.opener.open.call_count,2)
        self.assertTrue(all(call.args[0].get_header("Authorization") is None
                            for call in client.opener.open.call_args_list))

    def test_quota_short_throttle_has_one_explicit_wait_no_hidden_transport_retry(self):
        from ci_read_metrics import Metrics
        client=h.HTTP(metrics=Metrics())
        client.opener=Mock()
        def limit(delay):
            return urllib.error.HTTPError(h.PUBLIC_QUOTA_URL,429,"limit",{"Retry-After":str(delay)},None)
        # If both reads are throttled, the second must stop, not sleep again.
        client.opener.open.side_effect=[limit(20),limit(20)]
        with patch.object(h.time,"sleep") as wait,self.assertRaises(h.HttpFailure):
            h.wait_for_public_quota(client)
        wait.assert_called_once_with(20)
        self.assertEqual(client.opener.open.call_count,2)
        client.opener.open.reset_mock()
        client.opener.open.side_effect=limit(601)
        with patch.object(h.time,"sleep") as wait,self.assertRaisesRegex(ValueError,"quota unavailable"):
            h.wait_for_public_quota(client)
        wait.assert_not_called()
        client.opener.open.assert_called_once()

    def test_public_readback_budget_counts_every_rate_limit_wait(self):
        from ci_read_metrics import Metrics
        client=h.HTTP("fixture-token",metrics=Metrics(),publication_readback=True)
        client.opener=Mock()
        def limit(delay):
            return urllib.error.HTTPError("https://api.github.com",403,"limit",{"Retry-After":str(delay)},None)
        client.opener.open.side_effect=[limit(120),limit(100),response({"id":42}),
                                        limit(180),response({"id":42}),limit(200),response({"id":42}),limit(1)]
        with patch.object(h.time,"sleep") as wait:
            self.assertEqual(client.json("releases/tags/v1.0.0",public=True),{"id":42})
            self.assertEqual(client.public_readback_wait,380)
            self.assertEqual(client.json("releases/latest",public=True),{"id":42})
            self.assertEqual(client.public_readback_wait,200)
            self.assertEqual(client.json("releases/latest",public=True),{"id":42})
            self.assertEqual(client.public_readback_wait,0)
            with self.assertRaises(h.HttpFailure):
                client.json("releases/latest",public=True)
            self.assertEqual([x.args[0] for x in wait.call_args_list],[120,100,180,200])
        self.assertEqual(client.opener.open.call_count,8)
        self.assertTrue(all(x.args[0].get_header("Authorization") is None
                            for x in client.opener.open.call_args_list))

    def test_public_readback_extended_budget_is_only_for_anonymous_get(self):
        from ci_read_metrics import Metrics
        client=h.HTTP("fixture-token",metrics=Metrics(),publication_readback=True)
        client.opener=Mock()
        def limited(delay="300"):
            return urllib.error.HTTPError("https://api.github.com",403,"limit",
                                         {"Retry-After":delay},None)
        client.opener.open.side_effect=[limited(),response({"id":42}),limited(),response({"id":42}),limited()]
        with patch.object(h.time,"sleep") as wait:
            self.assertEqual(client.json("releases/latest",public=True),{"id":42})
            self.assertEqual(client.public_readback_wait,300)
            self.assertEqual(client.json("releases/latest",public=True),{"id":42})
            self.assertEqual(client.public_readback_wait,0)
            with self.assertRaises(h.HttpFailure):
                client.json("releases/latest",public=True)
            self.assertEqual([call.args[0] for call in wait.call_args_list],[300,300])
        for method,path,public,error in (("GET","releases/latest",False,limited()),
                                         ("POST","releases",False,limited()),
                                         ("GET","releases/latest",True,urllib.error.HTTPError(
                                             "https://api.github.com",403,"permission",{},None))):
            client.public_readback_wait=h.PUBLIC_READBACK_WAIT
            client.opener.open.reset_mock()
            client.opener.open.side_effect=error
            with patch.object(h.time,"sleep") as wait,self.assertRaises(h.HttpFailure):
                client.json(path,method,public=public)
            wait.assert_not_called()
            self.assertEqual(client.opener.open.call_count,1)
            self.assertEqual(client.public_readback_wait,h.PUBLIC_READBACK_WAIT)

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

    def test_bound_release_reads_exact_tag_and_never_falls_back_on_error(self):
        tag="v1.0.0"
        self.p.bind({"tag":tag,"source":self.source},42)
        self.api.json.return_value={"ref":"refs/tags/"+tag,
                                    "object":{"type":"commit","sha":self.source}}
        self.assertEqual(self.p.read_tag(tag),self.source)
        self.api.json.assert_called_once_with("git/ref/tags/"+tag)
        self.api.pages.assert_not_called()
        with self.assertRaisesRegex(ValueError,"foreign bound"):
            self.p.read_tag("v1.0.1")
        for status in (404,403,429):
            self.api.json.side_effect=h.HttpFailure("GET",status)
            with self.subTest(status=status),self.assertRaises(h.HttpFailure):
                self.p.read_tag(tag)
        self.api.pages.assert_not_called()
        self.api.json.side_effect=None
        self.api.json.return_value["object"]["type"]="tag"
        with self.assertRaisesRegex(ValueError,"recorded tag identity"):
            self.p.read_tag(tag)

    def test_draft_guard_observes_latest_release_and_exact_tag_once(self):
        tag="v1.0.0"
        value={"tag":tag,"source":self.source,"previous_latest_id":7,
               "notes":"notes","prerelease":False,"files":{}}
        self.p.bind(value,42)
        self.p.require_authorized=Mock()
        self.p.require_effect_source=Mock()
        release={"id":42,"tag_name":tag,"name":"BoxWeave "+tag,"body":"notes",
                 "draft":True,"prerelease":False,"target_commitish":self.source,"assets":[]}
        replies={"releases/latest":{"id":7,"draft":False,"prerelease":False},
                 "releases/42":release,"git/ref/tags/"+tag:
                     {"ref":"refs/tags/"+tag,"object":{"type":"commit","sha":self.source}}}
        self.api.json.side_effect=lambda path: replies[path]
        self.assertEqual(self.p._draft(42),{})
        self.assertEqual([x.args[0] for x in self.api.json.call_args_list],
                         ["releases/latest","releases/42","git/ref/tags/"+tag])
        replies["git/ref/tags/"+tag]["object"]["sha"]="b"*40
        with self.assertRaisesRegex(ValueError,"tag/source mismatch"):
            self.p._draft(42)
        self.api.pages.assert_not_called()

    def test_public_tag_uses_exact_credential_free_git_ref(self):
        ref="refs/tags/v1.0.0"
        row=(self.source+"\t"+ref+"\n").encode()
        with patch.dict(os.environ,{"GH_TOKEN":"private-fixture","GIT_CONFIG_COUNT":"1",
                                    "GIT_CONFIG_KEY_0":"http.extraHeader",
                                    "GIT_CONFIG_VALUE_0":"Authorization: fixture",
                                    "GIT_DIR":"/unexpected"}),patch.object(
                h.subprocess,"run",return_value=subprocess.CompletedProcess([],0,row,b"")) as run:
            self.assertEqual(self.p.public_tag("v1.0.0"),self.source)
            args,kwargs=run.call_args
            self.assertEqual(args[0][-3:],[h.PUBLIC_GIT_URL,ref,ref+"^{}"])
            self.assertIn("--exit-code",args[0])
            self.assertEqual(kwargs["env"]["GIT_TERMINAL_PROMPT"],"0")
            self.assertEqual(kwargs["env"]["GIT_CONFIG_NOSYSTEM"],"1")
            for key in ("GH_TOKEN","GIT_CONFIG_COUNT","GIT_CONFIG_KEY_0",
                        "GIT_CONFIG_VALUE_0","GIT_DIR","GITHUB_TOKEN"):
                self.assertNotIn(key,kwargs["env"])
            self.assertEqual(kwargs["timeout"],30)
        self.api.pages.assert_not_called()
        self.api.json.assert_not_called()
        cases=[
            (2,b"",None,None),
            (128,b"",RuntimeError,"unavailable"),
            (2,row,RuntimeError,"unavailable"),
            (0,b"",ValueError,"ambiguous or missing"),
            (0,row+row,ValueError,"ambiguous or missing"),
            (0,row+b"b"*40+b"\t"+ref.encode()+b"^{}\n",ValueError,"non-direct"),
            (0,b"b"*40+b"\t"+ref.encode()+b"-rc.1\n",ValueError,"invalid"),
            (0,b"bad\t"+ref.encode()+b"\n",ValueError,"invalid"),
            (0,b"\xff",ValueError,"invalid"),
        ]
        for rc,out,error,message in cases:
            with self.subTest(rc=rc,out=out),patch.object(h.subprocess,"run",
                    return_value=subprocess.CompletedProcess([],rc,out,b"private stderr")):
                if error:
                    with self.assertRaisesRegex(error,message):
                        self.p.public_tag("v1.0.0")
                else:
                    self.assertIsNone(self.p.public_tag("v1.0.0"))
        with patch.object(h.subprocess,"run",side_effect=subprocess.TimeoutExpired("git",30)):
            with self.assertRaisesRegex(RuntimeError,"unavailable"):
                self.p.public_tag("v1.0.0")
        with patch.object(h.subprocess,"run") as run:
            with self.assertRaises(ValueError):
                self.p.public_tag("refs/heads/v1")
            run.assert_not_called()

    def test_public_git_tag_real_remote_fixture_direct_and_annotated(self):
        with tempfile.TemporaryDirectory() as tmp:
            remote=Path(tmp)/"remote"
            subprocess.run(["git","init","-q",str(remote)],check=True,timeout=30)
            subprocess.run(["git","-C",str(remote),"-c","user.name=Fixture",
                            "-c","user.email=fixture@example.invalid","commit","-q",
                            "--allow-empty","-m","fixture"],check=True,timeout=30)
            source=subprocess.check_output(["git","-C",str(remote),"rev-parse","HEAD"],
                                           text=True,timeout=30).strip()
            subprocess.run(["git","-C",str(remote),"tag","v1.0.0"],check=True,timeout=30)
            subprocess.run(["git","-C",str(remote),"-c","user.name=Fixture",
                            "-c","user.email=fixture@example.invalid","tag","-a",
                            "v1.0.1","-m","annotated"],check=True,timeout=30)
            with patch.object(h,"PUBLIC_GIT_URL",remote.as_uri()):
                self.assertEqual(h.public_git_tag("v1.0.0"),source)
                self.assertIsNone(h.public_git_tag("v1.0.0-rc.1"))
                with self.assertRaisesRegex(ValueError,"non-direct"):
                    h.public_git_tag("v1.0.1")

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
