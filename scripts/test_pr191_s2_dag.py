"""Synthetic Actions transport and full original 23-lane receipt set.
No real hosted/native PASS is inferred from these fixtures.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import unittest
from unittest.mock import Mock, patch
import zipfile

import pr191_s2_ci_gate as gate
from pr191_s2_witness_map import ci_receipt
from release_candidate import REPO_ID
from release_artifact_fetch import Actions
from test_pr191_s2_witness_map import LANES, SOURCE, fixture, run as evaluate_log

ROOT = Path(__file__).resolve().parents[1]
EVENT = "d" * 40
RUN = 321
PR = 224
PREFIX = f"actions/runs/{RUN}"


def page(key, rows):
    return {key: rows, "total_count": len(rows)}


class DagFixture(unittest.TestCase):
    def setUp(self):
        repo = {"id": REPO_ID, "full_name": gate.REPO}
        self.run = {"id": RUN, "workflow_id": 999, "run_attempt": 1,
                    "head_sha": SOURCE, "event": "pull_request", "path": ".github/workflows/" + gate.DAG,
                    "status": "in_progress", "conclusion": None, "repository": repo, "head_repository": repo,
                    "pull_requests": [{"number": PR, "base": {"ref": "v1", "repo": repo},
                                       "head": {"sha": SOURCE, "repo": repo}}]}
        self.jobs, self.artifacts, self.receipts, self.zips = [], [], {}, {}
        self.now = datetime.now(timezone.utc)
        for i, lane in enumerate(LANES):
            self.add_lane(lane, i+101, i+201, 1)
        self.jobs.extend([
            {"id": 500, "name": "s2-native-blackbox", "run_id": RUN, "run_attempt": 1,
             "head_sha": SOURCE, "status": "in_progress", "conclusion": None},
            {"id": 501, "name": "n2-independent / installed-lifecycle (scoped-noquota)",
             "run_id": RUN, "run_attempt": 1, "head_sha": SOURCE,
             "status": "in_progress", "conclusion": None},
        ])
        self.client = Mock()
        self.client.get.side_effect = self.get
        self.client.archive.side_effect = lambda aid, target: target.write_bytes(self.zips[aid])

    def add_lane(self, lane, jid, aid, attempt):
        env = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
               "GITHUB_REPOSITORY": gate.REPO,
               "GITHUB_WORKFLOW_REF": gate.REPO + "/.github/workflows/" + gate.DAG + f"@refs/pull/{PR}/merge",
               "GITHUB_JOB": "s25-bridgehead-lab" if lane == "s25" else "installed-lifecycle",
               "GITHUB_EVENT_NAME": "pull_request", "GITHUB_SHA": EVENT,
               "GITHUB_RUN_ID": str(RUN), "GITHUB_RUN_ATTEMPT": str(attempt)}
        receipt = ci_receipt(evaluate_log(lane, fixture(lane)), env)
        steps = ["Retain sanitized lane locator"]
        if lane == "s25":
            steps += ["Validate isolated LAB scripts and independent verifier",
                      "Exact-source native L0 -> MCP L1 -> MCP L2, two Agents and independent verification"]
        else:
            steps += ["Index mapped lane only after all original lane checks",
                      "Exact-head native bootstrap, Scoped install, recovery and retirement",
                      "Require original installed lane assertions"]
        job = {"id": jid, "run_id": RUN, "run_attempt": attempt, "head_sha": SOURCE,
               "name": gate.dag_job_name(lane), "status": "completed", "conclusion": "success",
               "started_at": (self.now-timedelta(minutes=3)).isoformat(),
               "completed_at": (self.now-timedelta(seconds=10)).isoformat(),
               "steps": [{"name": x, "status": "completed", "conclusion": "success"} for x in steps]}
        artifact = {"id": aid, "name": f"pr191-s2-{lane}-attempt-{attempt}", "expired": False,
                    "expires_at": (self.now+timedelta(days=7)).isoformat(),
                    "created_at": (self.now-timedelta(minutes=1)).isoformat(),
                    "workflow_run": {"id": RUN, "head_sha": SOURCE, "repository_id": REPO_ID,
                                     "head_repository_id": REPO_ID}}
        self.receipts[aid] = receipt
        self.jobs.append(job)
        self.artifacts.append(artifact)
        self.seal(artifact, receipt)
        return job, artifact

    def seal(self, artifact, receipt):
        buf = io.BytesIO()
        name = "pr191-s25-lane.json" if receipt["report"]["lane"] == "s25" else "pr191-s2-lane.json"
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(name, json.dumps(receipt))
        raw = buf.getvalue()
        self.zips[artifact["id"]] = raw
        artifact.update(size_in_bytes=len(raw), digest="sha256:"+hashlib.sha256(raw).hexdigest())

    def get(self, path):
        if path == PREFIX:
            return deepcopy(self.run)
        if path == PREFIX + "/jobs?filter=all&per_page=100":
            return page("jobs", deepcopy(self.jobs))
        if path == PREFIX + f"/attempts/{self.run['run_attempt']}/jobs?per_page=100":
            return page("jobs", deepcopy([j for j in self.jobs if j["run_attempt"] == self.run["run_attempt"]]))
        if path == PREFIX + "/artifacts?per_page=100":
            return page("artifacts", deepcopy(self.artifacts))
        if path.startswith("actions/artifacts/"):
            return deepcopy(next(a for a in self.artifacts if a["id"] == int(path.rsplit("/", 1)[1])))
        raise AssertionError("unexpected endpoint " + path)

    def collect(self):
        return gate.dag_collect(self.client, SOURCE, PR, EVENT, RUN, self.run["run_attempt"], LANES)

    def locations(self, current=None):
        if current is None:
            current = [j for j in self.jobs if j["run_attempt"] == self.run["run_attempt"]]
        return gate.dag_locations(self.run, page("jobs", self.jobs), page("jobs", current),
                                  page("artifacts", self.artifacts), LANES, SOURCE)

    def rerun(self):
        self.run["run_attempt"] = 2
        consumer = next(j for j in self.jobs if j["id"] == 500)
        consumer.update(status="completed", conclusion="failure")
        self.jobs.append({**consumer, "id": 600, "run_attempt": 2, "status": "in_progress", "conclusion": None})
        return self.add_lane(LANES[1], 601, 701, 2)

    def test_critical_lane_cannot_be_substituted_by_old_mapped_job(self):
        job = next(j for j in self.jobs if j["name"] == gate.dag_job_name("scoped"))
        job["name"] = "n2-mapped / installed-lifecycle (scoped)"
        with self.assertRaisesRegex(ValueError, "missing DAG producer: scoped"):
            self.locations()

    def test_all_original_archives_and_72_markers_without_independent_wait(self):
        locs, report, receipts = self.collect()
        self.assertEqual(len(locs), 23)
        self.assertEqual(report["original_marker_rows"], 72)
        self.assertEqual(len(report["replacement_review_required"]), 24)
        self.assertEqual(len(receipts), 23)
        self.assertEqual(self.client.archive.call_count, 23)
        self.assertEqual(report["scope"], "CI_DECLARED_RECEIPT_INDEX_ONLY")
        self.assertEqual(report["public_wan"], "SEPARATE_C04_GATE_NOT_INFERRED")
        self.assertTrue(all(x["route"] == "SAME_RUN_PR_DAG" for x in locs.values()))

    def test_partial_rerun_selects_latest_actual_mapped_execution(self):
        new_job, new_artifact = self.rerun()
        locs, report, _ = self.collect()
        self.assertEqual(locs[LANES[1]]["attempt"], 2)
        self.assertEqual(locs[LANES[1]]["artifact_id"], new_artifact["id"])
        self.assertEqual(sum(x["attempt"] == 1 for x in locs.values()), 22)
        self.assertEqual(report["original_marker_rows"], 72)
        # A newer failure, skip, cancellation or pending job is never old PASS.
        for status, conclusion in (("completed", "failure"), ("completed", "skipped"),
                                   ("completed", "cancelled"), ("in_progress", None)):
            new_job.update(status=status, conclusion=conclusion)
            with self.assertRaisesRegex(ValueError, "latest DAG producer not successful"):
                self.locations()

    def retained_copy(self,job,jid,attempt=2):
        job["created_at"]=(self.now-timedelta(minutes=4)).isoformat()
        job["runner_group_name"]="GitHub Actions"
        job["runner_group_id"]=0
        return {**deepcopy(job),"id":jid,"run_attempt":attempt,
                "created_at":self.now.isoformat(),"runner_group_id":None}

    def test_actual_github_retained_job_shape_reuses_original_artifacts(self):
        self.run["run_attempt"]=2
        old=list(self.jobs[:len(LANES)])
        self.jobs.extend(self.retained_copy(j,800+i) for i,j in enumerate(old))
        consumer=next(j for j in self.jobs if j["id"]==500)
        consumer.update(status="completed",conclusion="success")
        self.jobs.append({**consumer,"id":999,"run_attempt":2,"status":"in_progress","conclusion":None})
        locs,report,_=self.collect()
        self.assertEqual(report["original_marker_rows"],72)
        self.assertEqual({v["attempt"] for v in locs.values()},{1})
        self.assertEqual({v["job_id"] for v in locs.values()},{j["id"] for j in old})
        self.assertEqual({call.args[0] for call in self.client.archive.call_args_list},
                         {a["id"] for a in self.artifacts})

    def test_retained_alias_drift_or_missing_prior_is_refused(self):
        self.run["run_attempt"]=2
        original=self.jobs[0]
        copy=self.retained_copy(original,800)
        self.jobs.append(copy)
        consumer=next(j for j in self.jobs if j["id"]==500)
        consumer.update(status="completed",conclusion="success")
        self.jobs.append({**consumer,"id":999,"run_attempt":2,"status":"in_progress","conclusion":None})
        self.locations()
        baseline=deepcopy(copy)
        for change in ({"head_sha":"f"*40},{"conclusion":"failure"},
                       {"steps":[]},{"runner_group_id":42},
                       {"completed_at":(self.now-timedelta(seconds=11)).isoformat()}):
            copy.update(change)
            with self.assertRaises(ValueError):
                self.locations()
            copy.clear();copy.update(deepcopy(baseline))
        self.jobs.remove(original)
        with self.assertRaisesRegex(ValueError,"unbound retained"):
            self.locations()

    def test_newer_actual_failure_cannot_be_hidden_by_copied_old_success(self):
        from ci_job_history import original_jobs
        original=self.jobs[0]
        alias=self.retained_copy(original,800,3)
        failure={**deepcopy(original),"id":801,"run_attempt":2,"conclusion":"failure",
                 "created_at":self.now.isoformat(),"started_at":self.now.isoformat(),
                 "completed_at":(self.now+timedelta(seconds=1)).isoformat()}
        alias["created_at"]=(self.now+timedelta(minutes=1)).isoformat()
        with self.assertRaisesRegex(ValueError,"unbound retained"):
            original_jobs([alias,failure,original])

    def test_attempt_census_must_include_current_consumer_and_new_producer(self):
        new_job, _ = self.rerun()
        current = [j for j in self.jobs if j["run_attempt"] == 2]
        with self.assertRaisesRegex(ValueError, "inventories disagree"):
            self.locations([j for j in current if j["id"] != new_job["id"]])
        self.jobs = [j for j in self.jobs if j["id"] != 600]
        with self.assertRaisesRegex(ValueError, "consumer not established"):
            self.locations()

    def test_missing_foreign_duplicate_job_and_original_gate(self):
        job = self.jobs[0]
        original = deepcopy(job)
        for key, value in (("head_sha", "e"*40), ("run_id", 999), ("run_attempt", 3)):
            job[key] = value
            with self.assertRaises(ValueError):
                self.locations()
            job.update(original)
        self.jobs.append({**job, "id": 999})
        with self.assertRaisesRegex(ValueError, "invalid DAG producer attempt"):
            self.locations()
        self.jobs.pop()
        job["steps"].pop()
        with self.assertRaisesRegex(ValueError, "missing successful evidence step"):
            self.locations()
        job.update(original)
        self.jobs.remove(job)
        with self.assertRaisesRegex(ValueError, "missing DAG producer"):
            self.locations()

    def test_missing_artifact_visibility_is_bounded(self):
        original = self.artifacts.pop()
        with patch.object(gate.time, "sleep") as sleep:
            with self.assertRaises(gate.ArtifactNotVisible):
                self.collect()
        self.assertEqual(sleep.call_count, 3)
        self.client.archive.assert_not_called()
        calls = 0
        real_get = self.get
        def get(path):
            nonlocal calls
            if path == PREFIX + "/artifacts?per_page=100":
                calls += 1
                if calls == 2:
                    self.artifacts.append(original)
            return real_get(path)
        self.client.get.side_effect = get
        with patch.object(gate.time, "sleep") as sleep:
            locs, _, _ = self.collect()
        self.assertEqual(len(locs), 23)
        self.assertEqual(sleep.call_count, 1)

    def test_foreign_route_or_wrong_run_attempt_receipt_denied(self):
        artifact = self.artifacts[0]
        original = deepcopy(self.receipts[artifact["id"]])
        for field, value in (("workflow_ref", gate.REPO+"/.github/workflows/"+gate.S25+f"@refs/pull/{PR}/merge"),
                             ("event_sha", SOURCE), ("run_id", 999), ("run_attempt", 2),
                             ("job", "foreign")):
            receipt = deepcopy(original)
            receipt["ci"][field] = value
            self.seal(artifact, receipt)
            with self.assertRaises(ValueError):
                self.collect()
        self.seal(artifact, original)

    def test_artifact_integrity_expiry_duplicate_and_metadata_drift(self):
        artifact = self.artifacts[0]
        raw = self.zips[artifact["id"]]
        self.zips[artifact["id"]] = b"tampered"
        with self.assertRaisesRegex(ValueError, "digest/size"):
            self.collect()
        self.zips[artifact["id"]] = raw
        artifact["expired"] = True
        with self.assertRaisesRegex(ValueError, "expired"):
            self.collect()
        artifact["expired"] = False
        self.artifacts.append({**artifact, "id": 999})
        with self.assertRaisesRegex(ValueError, "missing/expired/oversized"):
            self.collect()
        self.artifacts.pop()
        real = self.get
        self.client.get.side_effect = lambda path: ({**real(path), "digest": "sha256:"+"f"*64}
                    if path == "actions/artifacts/"+str(artifact["id"]) else real(path))
        with self.assertRaisesRegex(ValueError, "metadata drift"):
            self.collect()

    def test_duplicate_transcript_cannot_replace_conjunction(self):
        a, b = self.artifacts[:2]
        receipt = deepcopy(self.receipts[b["id"]])
        receipt["report"]["transcript_sha256"] = self.receipts[a["id"]]["report"]["transcript_sha256"]
        self.seal(b, receipt)
        with self.assertRaisesRegex(ValueError, "reused transcript"):
            self.collect()

    def test_run_identity_and_post_download_attempt_drift(self):
        for key, value in (("head_sha", "e"*40), ("path", ".github/workflows/other.yml"),
                           ("event", "push"), ("head_repository", {"id": 999, "full_name": gate.REPO})):
            old = self.run[key]
            self.run[key] = value
            with self.assertRaises(ValueError):
                self.collect()
            self.run[key] = old
        count = 0
        def get(path):
            nonlocal count
            result = self.get(path)
            if path == PREFIX:
                count += 1
                if count == 2:
                    result["run_attempt"] = 2
            return result
        self.client.get.side_effect = get
        with self.assertRaisesRegex(ValueError, "identity not established"):
            self.collect()

    def test_only_approved_actions_endpoint(self):
        client = Actions("test-token")
        path = PREFIX + "/jobs?filter=all&per_page=100"
        self.assertIn(path, client.request(path).full_url)
        self.assertIn("&page=2", client.request(path+"&page=2").full_url)
        with self.assertRaises(ValueError):
            client.request(path+"&other=1")


class RouteContract(unittest.TestCase):
    def test_complete_split_and_original_release_matrix(self):
        wf = ROOT / ".github/workflows"
        caller = (wf / gate.DAG).read_text()
        n2 = (wf / gate.N2).read_text()
        s25 = (wf / gate.S25).read_text()
        groups = [json.loads(x) for x in re.findall(r"^      modes: '(\[.*\])'$", caller, re.M)]
        self.assertEqual(len(groups), 3)
        critical, rest, independent = groups
        self.assertEqual(set(critical), gate.CRITICAL_N2)
        self.assertEqual(len(rest), 20)
        self.assertFalse(set(critical) & set(rest))
        mapped = critical + rest
        self.assertEqual(len(mapped), 22)
        self.assertEqual(len(independent), 11)
        self.assertEqual(set(mapped), set(LANES)-{"s25"})
        self.assertEqual(set(independent), gate.UNMAPPED_N2 | gate.PR_ONLY_N2)
        self.assertFalse(set(mapped) & set(independent))
        release = json.loads(re.search(r"mode: .*?\|\| '(\[.*?\])'", n2)[1])
        self.assertEqual(len(release), 29)
        self.assertEqual(set(release), set(mapped) | gate.UNMAPPED_N2)
        self.assertIn("needs: [release-version-scope, n2-critical, n2-mapped, s25]", caller)
        critical_block = caller.split("  n2-critical:\n", 1)[1].split("  native-build:", 1)[0]
        self.assertIn("needs: release-version-scope", critical_block)
        self.assertIn("local-build: true", critical_block)
        self.assertIn("!inputs.local-build", n2)
        self.assertEqual(gate.dag_job_name("scoped"), "n2-critical / installed-lifecycle (scoped)")
        self.assertEqual(gate.dag_job_name("scoped-s2-native"), "n2-critical / installed-lifecycle (scoped-s2-native)")
        self.assertIn("needs.release-version-scope.outputs.defer == 'true'", caller)
        self.assertIn('test "$N2_CRITICAL_RESULT" = success && test "$N2_RESULT" = success && test "$S25_RESULT" = success', caller)
        self.assertIn("pr191_s2_ci_gate.py --dag", caller)
        for producer in (n2, s25):
            self.assertNotIn("  pull_request:", producer)
            self.assertIn("workflow_call:", producer)
        self.assertIn("Optional portable MCP suite (advisory", n2)
        self.assertIn("name: p1b-scoped-nested-startup-evidence-attempt-", s25)


if __name__ == "__main__":
    unittest.main()
