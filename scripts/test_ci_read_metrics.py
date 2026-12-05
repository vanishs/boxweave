"""Measure the real transport boundary with controlled responses, not live effects."""
import io
import json
import unittest
from unittest.mock import Mock, patch
import urllib.error
import http.client
from pathlib import Path
import tempfile

from ci_read_metrics import Metrics, summarize
from release_artifact_fetch import Actions
from release_plan import Github, PlannerReadFailure
from release_publication_http import HTTP, HttpFailure
from release_intent_http import Transport, RequestFailed


def error(status, headers=None):
    return urllib.error.HTTPError("https://example.invalid/private?secret=fixture",status,
                                  "private body",headers or {},None)


def row(metrics,category,auth="authenticated"):
    return next(r for r in metrics.report()["rows"] if r["category"]==category and r["auth"]==auth)


class ReadMetrics(unittest.TestCase):
    def test_actual_attempts_bytes_backoff_and_sanitization(self):
        m=Metrics()
        a=Actions("fixture-secret-token",metrics=m)
        a._opener=Mock()
        a._opener.open.side_effect=[error(403,{"Retry-After":"2","X-RateLimit-Remaining":"0",
                                               "X-RateLimit-Reset":"unsafe-header"}),
                                   error(503),io.BytesIO(b'{"id":1}')]
        with patch("release_plan.time.sleep") as sleep:
            self.assertEqual(a.get("actions/runs/1"),{"id":1})
        r=row(m,"actions-metadata")
        self.assertEqual((r["logical"],r["attempts"],r["retries"],r["bytes_received"]), (1,3,2,8))
        self.assertEqual((r["rate_limited"],r["server_error"],r["backoff_ms"]), (1,1,4000))
        self.assertEqual(sleep.call_count,2)
        self.assertEqual(r["quota"]["remaining"],0)
        raw=json.dumps(m.report())
        for secret in ("fixture-secret-token","example.invalid","unsafe-header","private body","secret=fixture"):
            self.assertNotIn(secret,raw)

    def test_permission_and_not_found_never_retried(self):
        for code,kind in ((403,"permission_denied"),(404,"not_found")):
            m=Metrics()
            a=Actions("fixture",metrics=m)
            a._opener=Mock()
            a._opener.open.side_effect=error(code)
            with patch("release_plan.time.sleep") as sleep:
                with self.assertRaises(PlannerReadFailure) as exc:
                    a.get("actions/runs/1")
            self.assertFalse(exc.exception.rate_limited)
            sleep.assert_not_called()
            r=row(m,"actions-metadata")
            self.assertEqual(r["attempts"],1)
            self.assertEqual(r[kind],1)

    def test_rate_limit_reset_outside_budget(self):
        m=Metrics()
        a=Actions("fixture",metrics=m)
        a._opener=Mock()
        a._opener.open.side_effect=error(429,{"Retry-After":"3600","X-RateLimit-Remaining":"0","X-RateLimit-Reset":"9999999999"})
        with patch("release_plan.time.sleep") as sleep:
            with self.assertRaises(PlannerReadFailure) as exc:
                a.get("actions/runs/1")
        self.assertTrue(exc.exception.rate_limited)
        sleep.assert_not_called()
        self.assertEqual(row(m,"actions-metadata")["quota"]["reset"],9999999999)
        self.assertEqual(row(m,"actions-metadata")["attempts"],1)

    def test_signed_archive_redirect_separate_and_no_token(self):
        m=Metrics()
        a=Actions("fixture",metrics=m)
        a._opener=Mock()
        a._opener.open.side_effect=[error(302,{"Location":"https://artifact.example.invalid/file?signature=private"}),
                                    io.BytesIO(b"archive")]
        with tempfile.TemporaryDirectory() as d:
            a.archive(7,Path(d)/"archive.zip")
        api,download=a._opener.open.call_args_list
        self.assertEqual(api.args[0].get_header("Authorization"),"Bearer fixture")
        self.assertIsNone(download.args[0].get_header("Authorization"))
        self.assertEqual(row(m,"actions-archive")["redirects"],1)
        self.assertEqual(row(m,"actions-archive","signed-download")["bytes_received"],7)
        self.assertNotIn("signature",json.dumps(m.report()))

    def test_public_manifest_and_publication_independent(self):
        m=Metrics()
        g=Github("fixture",metrics=m)
        g.opener=Mock()
        g.opener.open.side_effect=[error(302,{"Location":"https://release-assets.githubusercontent.com/file?secret=1"}),
                                    io.BytesIO(b"{}")]
        self.assertEqual(g.manifest("v1.0.0"),b"{}")
        for call in g.opener.open.call_args_list:
            self.assertIsNone(call.args[0].get_header("Authorization"))
        self.assertEqual(row(m,"public-manifest","anonymous")["redirects"],1)
        self.assertEqual(row(m,"public-manifest","signed-download")["bytes_received"],2)
        h=HTTP("fixture",metrics=m)
        h.opener=Mock()
        h.opener.open.side_effect=[error(403,{"Retry-After":"1"}),io.BytesIO(b'{"id":2}')]
        with patch("release_publication_http.time.sleep"):
            self.assertEqual(h.json("",public=True),{"id":2})
        for call in h.opener.open.call_args_list:
            self.assertIsNone(call.args[0].get_header("Authorization"))
        self.assertEqual(row(m,"publication-metadata","anonymous")["attempts"],2)

    def test_writes_never_retry_even_rate_limit_or_lost_response(self):
        for exc in (error(429,{"Retry-After":"1"}),error(503),TimeoutError("fixture")):
            m=Metrics()
            h=HTTP("fixture",metrics=m)
            h.opener=Mock()
            h.opener.open.side_effect=exc
            with patch("release_publication_http.time.sleep") as sleep:
                with self.assertRaises((HttpFailure,RuntimeError)):
                    h.json("releases",method="POST",data={})
            sleep.assert_not_called()
            h.opener.open.assert_called_once()
            self.assertEqual(row(m,"publication-effect")["attempts"],1)
            t=Transport("fixture",metrics=m)
            t._opener=Mock()
            t._opener.open.side_effect=exc
            with self.assertRaises((RequestFailed,RuntimeError)):
                t.post("git/blobs",{"content":"{}","encoding":"utf-8"})
            t._opener.open.assert_called_once()
            self.assertEqual(row(m,"preparation-effect")["attempts"],1)

    def test_incomplete_body_counts_only_observed_bytes_and_retry(self):
        m=Metrics()
        a=Actions("fixture",metrics=m)
        a._opener=Mock()
        broken=Mock()
        broken.__enter__=Mock(return_value=broken)
        broken.__exit__=Mock(return_value=False)
        broken.read.side_effect=http.client.IncompleteRead(b"abc",5)
        a._opener.open.side_effect=[broken,io.BytesIO(b'{}')]
        with patch("release_plan.time.sleep"):
            self.assertEqual(a.get("actions/runs/1"),{})
        r=row(m,"actions-metadata")
        self.assertEqual((r["attempts"],r["bytes_received"],r["transport_error"],r["retries"]),(2,5,1,1))

    def test_archive_rate_limit_is_classified_without_redownload(self):
        m=Metrics()
        a=Actions("fixture",metrics=m)
        a._opener=Mock()
        a._opener.open.side_effect=error(429,{"Retry-After":"300"})
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(PlannerReadFailure) as exc:
                a.archive(7,Path(d)/"archive.zip")
            self.assertTrue(exc.exception.rate_limited)
        a._opener.open.assert_called_once()
        self.assertEqual(row(m,"actions-archive")["rate_limited"],1)

    def test_supplied_summary_is_strict_advisory(self):
        m=Metrics()
        m.add("actions-metadata","authenticated","attempts",6)
        report=summarize([m.report(),m.report()])
        self.assertEqual(report["scope"],"SUPPLIED_INVOCATION_RECORDS_ADVISORY")
        self.assertEqual(report["invocations"],2)
        self.assertEqual(report["rows"][0]["attempts"],12)
        bad=m.report()
        bad["rows"][0]["url"]="private"
        with self.assertRaises(ValueError):
            summarize([bad])
        bad=m.report()
        bad["rows"].append(bad["rows"][0])
        with self.assertRaises(ValueError):
            summarize([bad])

    def test_gh_counter_not_http_attempts(self):
        m=Metrics()
        m.add("legacy-gh","authenticated","commands",2)
        r=row(m,"legacy-gh")
        self.assertFalse(r["http_attempts_observed"])
        self.assertNotIn("attempts",r)


if __name__=="__main__":
    unittest.main()
