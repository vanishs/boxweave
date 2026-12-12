"""P1 inventory and uncertain transport regressions."""
import copy
import http.client
import io
import unittest
import urllib.error
from unittest.mock import Mock, patch
import release_acceptance as a
import release_artifact_fetch as f
import release_build_claim as claims
import release_intent_github as github
import release_intent_http as t
import release_plan as p
import release_prepared_build as build
import release_publication_http as pub

SOURCE="a"*40
PREFIX="commits/"+SOURCE
APP=15368

def suite(i,app=APP):
    return {"id":i,"head_sha":SOURCE,"app":{"id":app}}

def check(i,sid,status="completed",conclusion="success",app=APP,name="quality-gate"):
    return {"id":i,"head_sha":SOURCE,"app":{"id":app},"check_suite":{"id":sid},
            "name":name,"status":status,"conclusion":conclusion}

class QualityTests(unittest.TestCase):
    def test_normal(self):
        suites=[suite(1),suite(2,3)]
        read=Mock(side_effect=[suites,[check(1,1),check(2,2,app=3)],suites])
        self.assertEqual(a.quality_check(p.quality_inventory(read,SOURCE),SOURCE)["check_id"],1)
        self.assertEqual(read.call_count,3)
        self.assertEqual(read.call_args_list[1].args,(PREFIX+"/check-runs","check_runs"))
        self.assertEqual(read.call_args_list[1].kwargs,{"check_name":"quality-gate","filter":"all"})

    def test_ordinary_filtered_inventory_never_hides_newer_failure_or_foreign_app(self):
        suites=[suite(1),suite(2,3)]
        for status,conclusion in (("completed","failure"),("in_progress",None),("queued",None)):
            rows=[check(1,1),check(2,1,status,conclusion),check(3,2,app=3)]
            read=Mock(side_effect=[suites,rows,suites])
            with self.subTest(status=status),self.assertRaises(ValueError):
                a.quality_check(p.quality_inventory(read,SOURCE),SOURCE)
        read=Mock(side_effect=[suites,[check(1,1,name="other")],suites])
        with self.assertRaisesRegex(ValueError,"unexpected check name"):
            p.quality_inventory(read,SOURCE)

    def capped(self,count=1001,last=None,drift=False,duplicate=False):
        suites=[suite(i,3) for i in range(1,count+1)]
        suites[0]=suite(1);suites[-1]=suite(count)
        observations={}
        def read(path,collection,**query):
            observations[path]=observations.get(path,0)+1
            if path==PREFIX+"/check-suites":
                return copy.deepcopy(suites)
            self.assertEqual(query,{"check_name":"quality-gate","filter":"all"})
            self.assertEqual(collection,"check_runs")
            if path=="check-suites/1/check-runs":return [check(11,1)]
            if path==f"check-suites/{count}/check-runs":
                if duplicate:return [check(11,count)]
                if drift and observations[path]==2:return [check(12,count,"in_progress",None)]
                return [last or check(12,count)]
            raise AssertionError("unexpected endpoint "+path)
        return read,observations

    def test_cap_and_beyond(self):
        for count in (1000,1001,1500):
            with self.subTest(count=count):
                read,obs=self.capped(count)
                self.assertEqual(a.quality_check(p.quality_inventory(read,SOURCE),SOURCE)["check_id"],12)
                self.assertEqual(sum(obs.values()),6)
                self.assertNotIn(PREFIX+"/check-runs",obs)

    def test_newer_non_success(self):
        for status,conclusion in (("completed","failure"),("queued",None),("in_progress",None),("completed","cancelled")):
            with self.subTest(status=status,conclusion=conclusion),self.assertRaises(ValueError):
                a.quality_check(p.quality_inventory(self.capped(last=check(12,1001,status,conclusion))[0],SOURCE),SOURCE)

    def test_duplicate_and_drift(self):
        for kw in ({"duplicate":True},{"drift":True}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                p.quality_inventory(self.capped(**kw)[0],SOURCE)

    def test_wrong_suite_source_app_name(self):
        for row in (check(12,1),check(12,1001,app=3),check(12,1001,name="other"),{**check(12,1001),"head_sha":"b"*40}):
            with self.subTest(row=row),self.assertRaises(ValueError):
                p.quality_inventory(self.capped(last=row)[0],SOURCE)

    def test_suite_drift_duplicate(self):
        for suites in ([suite(1),suite(2)],[suite(1),suite(1)]):
            with self.assertRaises(ValueError):
                p.quality_inventory(Mock(side_effect=[[suite(1)],[check(1,1)],suites]),SOURCE)

    def test_budget_fail_closed(self):
        read=Mock(return_value=[suite(i) for i in range(1,1001)])
        with self.assertRaisesRegex(ValueError,"observation budget"):p.quality_inventory(read,SOURCE)
        read.assert_called_once()

    def test_adapters(self):
        api=Mock();suites={"total_count":1,"check_suites":[suite(1)]};runs={"total_count":1,"check_runs":[check(1,1)]}
        api.get.side_effect=[suites,runs,suites]
        self.assertEqual(f.quality_checks(api,SOURCE),runs["check_runs"])
        self.assertEqual(api.get.call_args_list[1].args,
                         (PREFIX+"/check-runs?check_name=quality-gate&filter=all&per_page=100",))
        client=f.Actions("fixture")
        for path in (PREFIX+"/check-suites?per_page=100",
                     PREFIX+"/check-runs?check_name=quality-gate&filter=all&per_page=100",
                     "check-suites/1/check-runs?check_name=quality-gate&filter=all&per_page=100&page=100"):
            self.assertTrue(client.request(path).full_url.endswith(path))
        for path in (PREFIX+"/check-runs?check_name=other&filter=all&per_page=100",
                     PREFIX+"/check-runs?check_name=quality-gate&filter=latest&per_page=100",
                     "check-suites/0/check-runs?check_name=quality-gate&filter=all&per_page=100","check-suites/1/check-runs?check_name=other&filter=all&per_page=100",PREFIX+"/check-suites?per_page=100&page=101"):
            with self.assertRaises(ValueError):client.request(path)
        http=Mock();http.pages.side_effect=[[suite(1)],[check(1,1)],[suite(1)]]
        self.assertEqual(github.GithubIntentAPI(http).check_runs(SOURCE),[check(1,1)])

class InventoryTests(unittest.TestCase):
    def test_filtered_run_limit(self):
        read=Mock(return_value={"total_count":1000,"workflow_runs":[{"id":i} for i in range(1,101)]})
        with self.assertRaisesRegex(ValueError,"filtered run limit"):p.counted_pages(read,"workflow_runs")
        read.assert_called_once()

    def test_counted_limit(self):
        def page(n):return {"total_count":10000,"artifacts":[{"id":i} for i in range((n-1)*100+1,n*100+1)]}
        read=Mock(side_effect=page)
        self.assertEqual(len(p.counted_pages(read,"artifacts")),10000)
        self.assertEqual(read.call_count,200)
        with self.assertRaises(ValueError):p.counted_pages(lambda n:{"total_count":10001,"artifacts":[]},"artifacts")

    def test_original_artifact_on_page_two(self):
        claim={"format":1,"intent_id":"1"*64,"plan_sha256":"2"*64,"tag":"v1.0.1","source":SOURCE,"dispatch_source":SOURCE,"run_id":11,"attempt":1}
        for arch in (None,"amd64","arm64"):
            first={"total_count":101,"artifacts":[{"id":i,"name":str(i)} for i in range(1,101)]}
            second={"total_count":101,"artifacts":[{"id":101,"name":claims.artifact_name(claim,arch)}]}
            api=Mock();api.get.side_effect=[first,second,first,second]
            with self.subTest(arch=arch),self.assertRaisesRegex(ValueError,"original artifact already exists"):build.refuse_existing(api,claim,arch)

class TransportTests(unittest.TestCase):
    def test_incomplete_read_retries_metadata(self):
        for client,access in ((p.Github("fixture"),lambda c:c.request("branches/v1")),(f.Actions("fixture"),lambda c:c.get(PREFIX+"/check-suites?per_page=100")),(t.Transport("fixture"),lambda c:c.get("branches/v1")),(pub.HTTP("fixture"),lambda c:c.json("branches/v1"))):
            opener=client.opener if isinstance(client,(p.Github,pub.HTTP)) else client._opener
            with patch.object(opener,"open",side_effect=[http.client.IncompleteRead(b"partial",10),io.BytesIO(b"{}")]) as op,patch("time.sleep") as sleep:
                self.assertEqual(access(client),{})
                self.assertEqual(op.call_count,2);sleep.assert_called_once()

    def test_uncertain_mutations_once(self):
        tx=t.Transport("fixture");h=pub.HTTP("fixture")
        for opener,call in ((tx._opener,lambda:tx.post("git/blobs",{"content":"fixture"})),(tx._opener,lambda:tx.put("pulls/42/merge",{"sha":SOURCE,"merge_method":"merge"})),(tx._opener,lambda:tx.patch("git/refs/heads/release-intent-journal",{"sha":SOURCE,"force":False})),(h.opener,lambda:h.json("git/refs","POST",{"ref":"refs/tags/v1.0.1","sha":SOURCE})),(h.opener,lambda:h.json("releases","POST",{"draft":True})),(h.opener,lambda:h.json("releases/42","PATCH",{"draft":False})),(h.opener,lambda:h.json("releases/assets/42","DELETE"))):
            for failure in (http.client.IncompleteRead(b"partial",10),TimeoutError(),urllib.error.HTTPError("https://example.invalid",503,"unavailable",{},None)):
                with patch.object(opener,"open",side_effect=failure) as op,patch("time.sleep") as sleep:
                    with self.assertRaises(RuntimeError):call()
                    op.assert_called_once();sleep.assert_not_called()

    def test_long_throttle_no_retry(self):
        op=Mock(side_effect=urllib.error.HTTPError("https://example.invalid",429,"limit",{"Retry-After":"3600"},None))
        with patch("time.sleep") as sleep,self.assertRaises(p.PlannerReadFailure):p.read_response(op,100,"fixture")
        op.assert_called_once();sleep.assert_not_called()

if __name__=="__main__":unittest.main()
