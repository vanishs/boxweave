import copy
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import urllib.error
import zipfile

import release_artifact_fetch as f
import release_candidate as c
import release_native_input as n
import test_release_candidate as fixture
from test_release_candidate import SOURCE, ROOT


def page(key, values):
    return {"total_count": len(values), key: values}


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        # Reuse the existing exact seven-file and original metadata fixture.
        self.fixture = fixture.CandidateTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        x = self.fixture
        now = datetime.now(timezone.utc)
        x.job.update(started_at=(now-timedelta(minutes=2)).isoformat(),
                     completed_at=(now-timedelta(seconds=10)).isoformat())
        x.meta.update(created_at=(now-timedelta(minutes=1)).isoformat(),
                      expires_at=(now+timedelta(days=7)).isoformat())
        x.run["status"] = "in_progress"
        self.api = Mock()
        self.results = {
            "actions/workflows/417231961/runs?event=push&head_sha="+SOURCE+"&per_page=100":
                page("workflow_runs", [x.run]),
            "actions/runs/11/attempts/1/jobs?per_page=100": page("jobs", [x.job]),
            "actions/runs/11/artifacts?per_page=100": page("artifacts", [x.meta]),
            "actions/artifacts/13": x.meta,
        }
        self.api.get.side_effect = lambda path: copy.deepcopy(self.results[path])
        self.api.archive.side_effect = lambda aid, dest: dest.write_bytes(x.archive.read_bytes())

    def test_shared_artifact_metadata_rechecks_every_bound_field(self):
        listed = copy.deepcopy(self.fixture.meta)
        endpoint = "actions/artifacts/13"
        self.assertEqual(f.read_artifact_metadata(self.api, listed), listed)
        self.api.get.assert_called_once_with(endpoint)
        for key in f.ARTIFACT_METADATA_FIELDS:
            with self.subTest(field=key):
                changed = {**listed, key: "changed"}
                self.results[endpoint] = changed
                with self.assertRaisesRegex(ValueError, "artifact metadata drift"):
                    f.read_artifact_metadata(self.api, listed)
        self.assertEqual(self.api.get.call_count, 1+len(f.ARTIFACT_METADATA_FIELDS))
        self.api.archive.assert_not_called()

    def test_acquire_original_and_stage(self):
        x = self.fixture
        output = x.d/"acquired"
        seal = f.acquire_rc(self.api,SOURCE,x.tag,ROOT,output,11,0)
        self.assertEqual(seal["original"]["artifact_id"],13)
        self.api.archive.assert_called_once()
        self.assertEqual(self.api.archive.call_args.args[0],13)
        sp = x.d/"seal.json"
        sp.write_text(json.dumps(seal))
        staged = x.d/"candidate"
        with patch.object(n.subprocess,"check_output",return_value=json.dumps({"version":x.tag[1:],"commit":SOURCE}).encode()):
            digest = n.stage(output,sp,ROOT,x.tag,SOURCE,staged)
        self.assertEqual(digest,seal["assets"]["files"][f"boxweave-{x.tag}-linux-amd64"]["sha256"])
        self.assertEqual(staged.read_bytes(),(x.assets/f"boxweave-{x.tag}-linux-amd64").read_bytes())

    def test_expired_or_wrong_run_or_attempt(self):
        x = self.fixture
        for key,value,other in [("run_attempt",2,False),("expired",True,True),
                                ("conclusion","failure",None)]:
            row = x.meta if other else x.run if other is False else x.job
            old = row[key]
            row[key] = value
            with self.assertRaises(ValueError):
                f.original_rc(self.api,SOURCE,x.tag,11,0)
            row[key] = old
        with self.assertRaisesRegex(ValueError,"wrong original"):
            f.original_rc(self.api,SOURCE,x.tag,99,0)
        self.api.archive.assert_not_called()

    def test_ambiguous_run_and_incomplete_inventory(self):
        x = self.fixture
        key = next(iter(self.results))
        self.results[key] = page("workflow_runs",[x.run,{**x.run,"id":99}])
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            f.original_rc(self.api,SOURCE,x.tag,seconds=0)
        self.results[key] = {"total_count":2,"workflow_runs":[x.run]}
        with self.assertRaisesRegex(ValueError,"incomplete"):
            f.original_rc(self.api,SOURCE,x.tag,seconds=0)

    def test_archive_corruption_stops_before_stage(self):
        x = self.fixture
        self.api.archive.side_effect = lambda aid,dest: dest.write_bytes(b"not the original")
        with self.assertRaisesRegex(ValueError,"digest/size mismatch"):
            f.acquire_rc(self.api,SOURCE,x.tag,ROOT,x.d/"acquired",11,0)
        self.assertFalse((x.d/"acquired").exists())

    def test_stage_rejects_tamper_and_foreign_identity(self):
        x = self.fixture
        output = x.d/"acquired"
        seal = f.acquire_rc(self.api,SOURCE,x.tag,ROOT,output,11,0)
        sp=x.d/"seal.json"
        sp.write_text(json.dumps(seal))
        (output/"install.sh").write_bytes(b"foreign")
        with patch.object(n.subprocess,"check_output") as execute:
            with self.assertRaises(ValueError):
                n.stage(output,sp,ROOT,x.tag,SOURCE,x.d/"candidate")
            execute.assert_not_called()


class OrdinaryProtectedArchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.d = Path(self.temp.name)
        self.claim = {"format": 1, "intent_id": "a"*64, "plan_sha256": "b"*64,
                      "source": SOURCE, "dispatch_source": SOURCE, "tag": "v1.3.0-rc.1",
                      "run_id": 999, "attempt": 1}
        self.arch = "amd64"
        self.name = "boxweave-v1.3.0-rc.1-linux-amd64"
        import struct
        data = bytearray(64)
        data[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<H", data, 18, 62)
        self.binary = bytes(data)
        self.archive = self.d/"ordinary.zip"
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr(self.name, self.binary)
        now = datetime.now(timezone.utc)
        repo = {"id": c.REPO_ID}
        self.run = {"id": 11, "run_attempt": 1, "head_sha": SOURCE, "repository": repo,
                    "head_repository": repo, "workflow_id": 411809115, "event": "push",
                    "path": ".github/workflows/quality-gate.yml", "head_branch": "v1",
                    "status": "completed", "conclusion": "success"}
        self.job = {"id": 12, "name": "distribution-build / v1-linux-amd64-cgobuild",
                    "run_id": 11, "run_attempt": 1, "head_sha": SOURCE,
                    "status": "completed", "conclusion": "success",
                    "started_at": (now-timedelta(minutes=2)).isoformat(),
                    "completed_at": (now-timedelta(seconds=10)).isoformat(),
                    "steps": [{"name": name, "status": "completed", "conclusion": "success"}
                              for name in ("Verify native target, source version, CGO and build exact candidate",
                                           "Run actions/upload-artifact@v4")]}
        self.meta = {"id": 13, "name": "v1-linux-amd64-candidate", "expired": False,
                     "workflow_run": {"id": 11, "head_sha": SOURCE, "repository_id": c.REPO_ID,
                                      "head_repository_id": c.REPO_ID},
                     "created_at": (now-timedelta(minutes=1)).isoformat(),
                     "expires_at": (now+timedelta(days=7)).isoformat(),
                     "size_in_bytes": self.archive.stat().st_size,
                     "digest": "sha256:"+c.sha(self.archive.read_bytes())}
        query = "actions/workflows/quality-gate.yml/runs?event=push&head_sha="+SOURCE+"&per_page=100"
        self.api = Mock()
        self.api.get.side_effect = lambda path: copy.deepcopy({
            query: page("workflow_runs", [self.run]), "actions/runs/11": self.run,
            "actions/runs/11/attempts/1/jobs?per_page=100": page("jobs", [self.job]),
            "actions/runs/11/artifacts?per_page=100": page("artifacts", [self.meta]),
            "actions/artifacts/13": self.meta}[path])
        self.api.archive.side_effect = lambda aid, dest: dest.write_bytes(self.archive.read_bytes())

    def test_exact_producer_and_bytes(self):
        output = self.d/"acquired"
        proof = f.acquire_protected_rc1_arch(self.api, self.claim, self.arch, output)
        self.assertEqual(proof["artifact_id"], 13)
        self.assertEqual(proof["binary"], {"sha256": c.sha(self.binary), "size": len(self.binary)})
        self.assertEqual((output/self.name).read_bytes(), self.binary)
        self.api.archive.assert_called_once()

    def test_lightweight_pr_adoption_before_unrelated_checks_complete(self):
        from release_repository import PRODUCTION
        from release_rc_source import V1_LINEAGE_ANCHOR
        base="c"*40
        repo={"id":c.REPO_ID}
        claim={**self.claim,"format":2,"dispatch_source":base,"source_version":"1.3.0",
               "rc_origin":{"format":1,"kind":"branch","repository":PRODUCTION.plan_identity(),
                   "ref":"refs/heads/feat/topic","source":SOURCE,"controller_source":base,
                   "lineage_anchor":V1_LINEAGE_ANCHOR,"pr":{"number":42,"base_source":base}}}
        self.run.update(event="pull_request",head_branch="feat/topic",status="in_progress",conclusion=None,
            pull_requests=[{"number":42,"head":{"sha":SOURCE,"repo":repo},
                            "base":{"sha":base,"ref":"v1","repo":repo}}])
        query="actions/workflows/quality-gate.yml/runs?event=pull_request&head_sha="+SOURCE+"&per_page=100"
        self.api.get.side_effect=lambda path:copy.deepcopy({
            query:page("workflow_runs",[self.run]),"actions/runs/11":self.run,
            "actions/runs/11/attempts/1/jobs?per_page=100":page("jobs",[self.job]),
            "actions/runs/11/artifacts?per_page=100":page("artifacts",[self.meta]),
            "actions/artifacts/13":self.meta}[path])
        proof=f.acquire_protected_rc1_arch(self.api,claim,self.arch,self.d/"pr")
        self.assertEqual(proof["artifact_id"],13)
        self.api.archive.reset_mock()
        self.run["pull_requests"][0]["number"]=43
        with self.assertRaisesRegex(ValueError,"PR association mismatch"):
            f.acquire_protected_rc1_arch(self.api,claim,self.arch,self.d/"foreign")
        with self.assertRaisesRegex(ValueError,"embedded VERSION differs"):
            f.acquire_protected_rc1_arch(self.api,{**claim,"source_version":"1.2.0"},self.arch,self.d/"version")
        self.api.archive.assert_not_called()

    def test_other_tag_no_api_read(self):
        for tag in ("v1.3.0", "v1.3.0-rc.2"):
            with self.assertRaises(ValueError):
                f.acquire_protected_rc1_arch(self.api, {**self.claim, "tag": tag}, self.arch, self.d/"x")
        self.api.get.assert_not_called()

    def test_wrong_or_unavailable_original_never_adopted(self):
        for row, key, value in ((self.run, "run_attempt", 2), (self.run, "head_branch", "topic"),
                                (self.run, "workflow_id", 999), (self.run, "status", "in_progress"),
                                (self.job, "head_sha", "e"*40), (self.job, "conclusion", "failure"),
                                (self.job, "steps", []), (self.meta, "expired", True),
                                (self.meta, "name", "foreign-artifact")):
            old = row[key]
            row[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                f.acquire_protected_rc1_arch(self.api, self.claim, self.arch, self.d/"x")
            row[key] = old
        self.api.archive.assert_not_called()
        self.api.archive.side_effect = lambda aid, dest: dest.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            f.acquire_protected_rc1_arch(self.api, self.claim, self.arch, self.d/"x")

    def test_latest_attempt_change_after_download(self):
        def download(aid, dest):
            dest.write_bytes(self.archive.read_bytes())
            self.run["run_attempt"] = 2
        self.api.archive.side_effect = download
        with self.assertRaisesRegex(ValueError, "changed during acquisition"):
            f.acquire_protected_rc1_arch(self.api, self.claim, self.arch, self.d/"x")

    def test_rc_version_and_recipe_refusal_do_not_read_artifacts(self):
        import release_prepared_build as prep
        from contextlib import redirect_stdout
        binary=self.d/self.name
        for version,stage in (("1.2.0","SOURCE_VERSION"),("1.3.0","REVIEWED_RECIPE")):
            with self.subTest(stage=stage), patch.object(prep.policy,"git",side_effect=[b"old",b"new"]) as git, \
                    patch.object(prep,"build") as build, redirect_stdout(io.StringIO()) as out:
                claim={**self.claim,"format":2,"source_version":version}
                prep.build_or_adopt(self.api,claim,self.arch,binary,self.d,controller=self.d)
                build.assert_called_once_with(claim["tag"][1:],SOURCE,self.arch,binary,self.d)
                self.assertIn("reason=EXACT_ORIGINAL_UNAVAILABLE stage="+stage,out.getvalue())
                self.assertEqual(git.call_count,0 if stage=="SOURCE_VERSION" else 2)
            self.api.get.assert_not_called()
            self.api.archive.assert_not_called()

    def test_prepared_build_adopts_or_rebuilds_without_changing_claim(self):
        import release_prepared_build as prep
        binary = self.d/self.name
        with patch.object(prep.release_licenses, "check_binary") as licenses, \
                patch.object(prep, "smoke") as smoke, patch.object(prep, "build") as build:
            prep.build_or_adopt(self.api, self.claim, self.arch, binary, self.d)
            self.assertEqual(binary.read_bytes(), self.binary)
            self.assertTrue(binary.stat().st_mode & 0o100)
            licenses.assert_called_once()
            smoke.assert_called_once()
            build.assert_not_called()
            binary.unlink()
            smoke.side_effect = ValueError("fixture invalid build-info")
            prep.build_or_adopt(self.api, self.claim, self.arch, binary, self.d)
            build.assert_called_once_with(self.claim["tag"][1:], SOURCE, self.arch, binary, self.d)
            self.assertFalse(binary.exists())
        self.api.reset_mock()
        with patch.object(prep, "build") as build:
            prep.build_or_adopt(self.api, {**self.claim, "tag": "v1.3.0"}, self.arch, binary, self.d)
            build.assert_called_once()
        self.api.get.assert_not_called()


class InventoryTests(unittest.TestCase):
    def test_complete_inventory_includes_later_quality_gate(self):
        checks = [{"id": i} for i in range(1, 104)]
        checks[-1]["name"] = "quality-gate"
        api = Mock()
        api.get.side_effect = [
            {"total_count": 103, "check_runs": checks[:100]},
            {"total_count": 103, "check_runs": checks[100:]},
        ] * 2
        path = "commits/" + SOURCE + "/check-runs?filter=all&per_page=100"
        self.assertEqual(f.inventory(api, path, "check_runs"), checks)
        self.assertEqual(api.get.call_args_list[-1].args, (path + "&page=2",))
        self.assertEqual(api.get.call_count, 4)

    def test_jobs_and_artifacts_multipage_exact_boundary(self):
        for key in ("jobs", "artifacts"):
            with self.subTest(key=key):
                items = [{"id": i} for i in range(1, 201)]
                api = Mock()
                api.get.side_effect = [
                    {"total_count": 200, key: items[:100]},
                    {"total_count": 200, key: items[100:]},
                ] * 2
                self.assertEqual(f.inventory(api, "fixture?per_page=100", key), items)
                self.assertEqual(api.get.call_count, 4)

    def test_incomplete_duplicate_or_drifting_pages_fail_closed(self):
        first = {"total_count": 101, "check_runs": [{"id": i} for i in range(1, 101)]}
        for second in (
            {"total_count": 101, "check_runs": []},
            {"total_count": 102, "check_runs": [{"id": 101}, {"id": 102}]},
            {"total_count": 101, "check_runs": [{"id": 100}]},
            {"total_count": 101, "check_runs": [{"id": True}]},
        ):
            with self.subTest(second=second):
                api = Mock()
                api.get.side_effect = [first, second]
                with self.assertRaises(ValueError):
                    f.inventory(api, "fixture?per_page=100", "check_runs")

    def test_same_count_replacement_fails_closed(self):
        first = {"total_count": 101, "check_runs": [{"id": i} for i in range(1, 101)]}
        api = Mock()
        api.get.side_effect = [first, {"total_count": 101, "check_runs": [{"id": 101}]},
                               first, {"total_count": 101, "check_runs": [{"id": 102}]}]
        with self.assertRaisesRegex(ValueError, "changed during pagination"):
            f.inventory(api, "fixture?per_page=100", "check_runs")

    def test_mutable_census_discards_short_snapshot_and_recovers(self):
        from ci_read_metrics import Metrics
        import contextlib
        for key in ("jobs","artifacts"):
            items=[{"id":i} for i in range(1,13)]
            api=f.Actions("fixture-token")
            api.metrics=Metrics()
            with patch.object(api,"get",side_effect=[{"total_count":12,key:items[:-1]},
                                                     {"total_count":12,key:items}]) as get, patch("release_plan.time.sleep") as wait, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(f.inventory(api,"fixture?per_page=100",key),items)
            self.assertEqual(get.call_count,2)
            wait.assert_called_once()
            self.assertIn("expected=12 actual=11 attempt=1",out.getvalue())
            self.assertNotIn("fixture-token",out.getvalue())
            self.assertEqual(api.metrics.report()["rows"][0]["retries"],1)

    def test_mutable_census_exhaustion_and_no_retry_for_malformed_or_permission(self):
        from release_plan import InventorySnapshotChanged,PlannerReadFailure
        path="fixture?per_page=100"
        api=Mock()
        api.get.return_value={"total_count":2,"artifacts":[{"id":1}]}
        with patch("release_plan.time.sleep") as wait,self.assertRaises(InventorySnapshotChanged):
            f.inventory(api,path,"artifacts")
        self.assertEqual(api.get.call_count,3)
        self.assertEqual(wait.call_count,2)
        for key,payload in (("artifacts",{"total_count":3,"artifacts":[{"id":1},{"id":1}]}),
                            ("artifacts",{"total_count":2,"artifacts":[{"id":True}]}),
                            ("artifacts",{"total_count":"2","artifacts":[]}),
                            ("workflow_runs",{"total_count":1000,"workflow_runs":[]})):
            api=Mock()
            api.get.return_value=payload
            with self.subTest(payload=payload),patch("release_plan.time.sleep") as wait,self.assertRaises(ValueError):
                f.inventory(api,path,key)
            api.get.assert_called_once()
            wait.assert_not_called()
        api=Mock()
        api.get.side_effect=PlannerReadFailure("Actions metadata",403)
        with patch("release_plan.time.sleep") as wait,self.assertRaises(PlannerReadFailure):
            f.inventory(api,path,"artifacts")
        api.get.assert_called_once()
        wait.assert_not_called()

    def test_mutable_census_restarts_from_page_one_on_count_drift_and_reorder(self):
        key="artifacts";path="fixture?per_page=100"
        items=[{"id":i} for i in range(1,102)]
        def page(rows,total=101):
            return {key:rows,"total_count":total}
        stable=[page(items[:100]),page(items[100:])]
        api=Mock()
        api.get.side_effect=[stable[0],page([{"id":101},{"id":102}],102),*stable,*stable]
        with patch("release_plan.time.sleep") as wait:
            self.assertEqual(f.inventory(api,path,key),items)
        wait.assert_called_once()
        self.assertEqual([c.args[0] for c in api.get.call_args_list],[path,path+"&page=2"]*3)
        api=Mock()
        reversed_items=list(reversed(items))
        api.get.side_effect=[*stable,page(reversed_items[:100]),page(reversed_items[100:]),*stable,*stable]
        with patch("release_plan.time.sleep") as wait:
            self.assertEqual(f.inventory(api,path,key),items)
        wait.assert_called_once()
        self.assertEqual(api.get.call_count,8)
        api=Mock()
        api.get.side_effect=[*stable,stable[0],page([{"id":999}])]
        with patch("release_plan.time.sleep") as wait,self.assertRaisesRegex(ValueError,"changed during pagination"):
            f.inventory(api,path,key)
        wait.assert_not_called()

    def test_filtered_run_cap_checked_on_later_page_before_retry(self):
        from release_plan import counted_pages
        key="workflow_runs"
        read=Mock(side_effect=[{"total_count":999,key:[{"id":i} for i in range(1,101)]},
                               {"total_count":1000,key:[{"id":i} for i in range(101,201)]}])
        with patch("release_plan.time.sleep") as wait,self.assertRaisesRegex(ValueError,"filtered run limit"):
            counted_pages(read,key,retry_snapshot=True)
        wait.assert_not_called()
        self.assertEqual(read.call_count,2)

    def test_metadata_read_retries_transient_but_not_authorization(self):
        client = f.Actions("test-token")
        client._opener = Mock()
        path = "commits/" + SOURCE + "/check-runs?filter=all&per_page=100"
        for failure in (urllib.error.HTTPError("https://api.github.com", 429, "limit", {"Retry-After": "1"}, None),
                        urllib.error.HTTPError("https://api.github.com", 503, "unavailable", {}, None),
                        TimeoutError("fixture")):
            client._opener.reset_mock()
            client._opener.open.side_effect = [failure, io.BytesIO(b'{"total_count":0,"check_runs":[]}')]
            with patch("release_plan.time.sleep") as wait:
                self.assertEqual(client.get(path)["total_count"], 0)
                wait.assert_called_once()
            self.assertEqual(client._opener.open.call_count, 2)
        client._opener.reset_mock()
        client._opener.open.side_effect = urllib.error.HTTPError("https://api.github.com", 403, "denied", {}, None)
        with patch("release_plan.time.sleep") as wait:
            with self.assertRaises(RuntimeError):
                client.get(path)
            wait.assert_not_called()
        client._opener.open.assert_called_once()

    def test_bounded_page_allowlist(self):
        client = f.Actions("test-token")
        path = "commits/" + SOURCE + "/check-runs?filter=all&per_page=100"
        self.assertTrue(client.request(path + "&page=2").full_url.endswith("&page=2"))
        for suffix in ("&page=0", "&page=101", "&page=2&other=1"):
            with self.assertRaises(ValueError):
                client.request(path + suffix)
        with self.assertRaises(ValueError):
            client.request("actions/artifacts/13/zip&page=2")
        self.assertTrue(client.request("actions/jobs/123").full_url.endswith("/actions/jobs/123"))
        for path in ("actions/jobs/0","actions/jobs/123/logs","actions/jobs/123?x=1","actions/jobs/123&page=2"):
            with self.assertRaises(ValueError):
                client.request(path)


class RedirectTests(unittest.TestCase):
    def test_archive_redirect_uses_no_token(self):
        client=f.Actions("test-token")
        client._opener=Mock()
        first=urllib.error.HTTPError("https://api.github.com",302,"redirect",
                    {"Location":"https://artifact.example.invalid/signed?key=fixture"},None)
        client._opener.open.side_effect=[first,io.BytesIO(b"zip")]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"a.zip"
            client.archive(13,path)
            self.assertEqual(path.read_bytes(),b"zip")
        calls=client._opener.open.call_args_list
        self.assertEqual(calls[0].args[0].get_header("Authorization"),"Bearer test-token")
        self.assertIsNone(calls[1].args[0].get_header("Authorization"))
        self.assertEqual(calls[1].args[0].full_url,"https://artifact.example.invalid/signed?key=fixture")

    def test_no_write_endpoint(self):
        client=f.Actions("test-token")
        with self.assertRaises(ValueError):
            client.request("releases")


if __name__=="__main__":
    unittest.main()
