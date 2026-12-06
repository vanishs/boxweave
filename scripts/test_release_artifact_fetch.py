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
