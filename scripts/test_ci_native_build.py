"""Native input planning and original immutable artifact fixtures, no host effects."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

import ci_native_build as build
import ci_native_modes as lanes
import pr191_s2_ci_gate as dag
from release_candidate import REPO_ID
from pr191_s2_witness_map import load_map

SOURCE = "a"*40
RUN = 42
PR = 224
ROOT = Path(__file__).resolve().parents[1]


class LanePlan(unittest.TestCase):
    def test_all_modes_and_exact_workflow_flag_parity(self):
        data = lanes.manifest()
        release, pr = lanes.modes("release"), lanes.modes("pr")
        self.assertEqual((len(release), len(pr)), (29, 32))
        self.assertEqual(set(pr)-set(release), dag.PR_ONLY_N2)
        mapped = {m for row in load_map() for m in row["requires"]} - {"s25"}
        self.assertEqual(set(release), mapped | dag.UNMAPPED_N2)
        root = ROOT/".github/workflows"
        n2 = (root/dag.N2).read_text()
        prepared = (root/"v1-release-orchestration.yml").read_text().split("\n  prepared-n2:\n")[1].split("\n  prepared-s25:")[0]
        for key, entry in data["mode_env"].items():
            expr = re.search(r"^      "+key+r": \$\{\{ (.*?) \}\}$", n2, re.M)[1]
            self.assertEqual(dict(re.findall(r"matrix.mode == '([^']+)' && '([^']*)'", expr)), entry["modes"])
            self.assertEqual(re.search(r" \|\| '([^']*)'$", expr)[1], entry["default"])
            if key == "PR211_SUITE":
                self.assertIn("PR211_SUITE: ''", prepared)
            else:
                self.assertIn("      "+key+": "+chr(36)+"{{ "+expr+" }}", prepared)
        self.assertEqual(json.loads(re.search(r"mode: .*?\|\| '(\[.*?\])'", n2)[1]), release)
        for mode in pr:
            row = lanes.describe(mode, "pr")
            self.assertEqual(lanes.verify_env(dict(row["env"], GITHUB_EVENT_NAME="pull_request")), row)
            self.assertEqual(row["candidate_b"], "n2-b")
            if mode in release:
                row = lanes.describe(mode, "release")
                self.assertEqual(lanes.verify_env(dict(row["env"], GITHUB_EVENT_NAME="push")), row)
                self.assertEqual(row["candidate_a"], "original-sealed-release")

    def test_unknown_conflicting_and_pr_only_release_rejected(self):
        for lane in ("unknown", "scoped-pr211-local"):
            with self.assertRaises(ValueError):
                lanes.describe(lane, "release")
        row = lanes.describe("scoped-noquota", "pr")
        env = dict(row["env"], GITHUB_EVENT_NAME="pull_request")
        for key, value in (("P1B_S2_PHYSICAL_QUOTA", "1"), ("P1B_S2_NOQUOTA", "0"),
                           ("PR178_SCOPED_N2", "0"), ("PR188_OFFLINE_RETIREMENT", "1")):
            with self.assertRaises(ValueError):
                lanes.verify_env({**env, key: value})
        self.assertIn("without quota", row["storage"])


class OriginalBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.expected = {"source": SOURCE, "tree": "b"*40, "toolchain": "c"*64}
        repo = {"id": REPO_ID, "full_name": dag.REPO}
        self.run = {"id": RUN, "workflow_id": 123, "run_attempt": 1, "head_sha": SOURCE,
                    "event": "pull_request", "path": ".github/workflows/"+dag.DAG, "status": "in_progress",
                    "repository": repo, "head_repository": repo,
                    "pull_requests": [{"number": PR, "head": {"sha": SOURCE, "repo": repo},
                                       "base": {"ref": "v1", "repo": repo}}]}
        now = datetime.now(timezone.utc)
        self.job = {"id": 43, "run_id": RUN, "run_attempt": 1, "head_sha": SOURCE,
                    "name": build.BUILD_JOB, "status": "completed", "conclusion": "success",
                    "started_at": (now-timedelta(minutes=2)).isoformat(),
                    "completed_at": (now-timedelta(seconds=10)).isoformat(),
                    "steps": [{"name": s, "status": "completed", "conclusion": "success"}
                              for s in (build.BUILD_STEP, build.UPLOAD_STEP)]}
        self.meta = {"id": 44, "name": "pr-native-build-attempt-1", "expired": False,
                     "expires_at": (now+timedelta(days=1)).isoformat(),
                     "created_at": (now-timedelta(minutes=1)).isoformat(),
                     "workflow_run": {"id": RUN, "head_sha": SOURCE, "repository_id": REPO_ID,
                                      "head_repository_id": REPO_ID}}
        self.contents = {"candidate-a": b"dev-a", "candidate-b": b"dev-b", "install-tests": b"guard-tests"}
        self.manifest = {"format": 1, **self.expected, "run_id": RUN, "pr": PR, "attempt": 1,
                         "files": {k: {"size":len(v), "sha256":hashlib.sha256(v).hexdigest()}
                                   for k,v in self.contents.items()}}
        self.seal()
        self.api = Mock()
        self.api.get.side_effect = self.get
        self.api.archive.side_effect = lambda aid,path: path.write_bytes(self.archive)
        event = self.root/"event.json"
        event.write_text(json.dumps({"pull_request": {**self.run["pull_requests"][0], "number": PR}}))
        ref = f"refs/pull/{PR}/merge"
        self.env = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                    "GITHUB_REPOSITORY": dag.REPO, "GITHUB_REPOSITORY_ID": str(REPO_ID),
                    "GITHUB_EVENT_NAME": "pull_request", "GITHUB_RUN_ATTEMPT": "1",
                    "GITHUB_EVENT_PATH":str(event), "GITHUB_REF":ref, "GITHUB_RUN_ID":str(RUN),
                    "GITHUB_WORKFLOW_REF":dag.REPO+"/.github/workflows/"+dag.DAG+"@"+ref,
                    "GITHUB_JOB":"installed-lifecycle"}
        self.destination = self.root/"verified"

    def seal(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            for k,v in self.contents.items():
                z.writestr(k,v)
            z.writestr(build.MANIFEST,json.dumps(self.manifest))
        self.archive = buffer.getvalue()
        self.meta.update(size_in_bytes=len(self.archive), digest="sha256:"+hashlib.sha256(self.archive).hexdigest())

    def get(self, path):
        prefix=f"actions/runs/{RUN}"
        if path == prefix:
            return deepcopy(self.run)
        if path == prefix+"/attempts/1/jobs?per_page=100":
            return {"jobs":[deepcopy(self.job)],"total_count":1}
        if path == prefix+"/artifacts?per_page=100":
            return {"artifacts":[deepcopy(self.meta)],"total_count":1}
        if path == "actions/artifacts/44":
            return deepcopy(self.meta)
        raise AssertionError(path)

    def acquire(self):
        # Transport, manifest, digest and context are real; fake bytes never execute.
        with patch.object(build,"fingerprint",return_value=self.expected), patch.object(build,"validate") as validate:
            build.acquire(self.api,SOURCE,self.destination,self.env)
            return validate

    def test_original_bound_acquisition(self):
        v=self.acquire()
        self.assertEqual(v.call_count,3)
        self.assertEqual((self.destination/"candidate-a").read_bytes(),b"dev-a")
        self.assertEqual(json.loads((self.destination/build.ACQUISITION).read_text())["artifact_id"],44)
        self.assertEqual(self.api.archive.call_args.args[0],44)

    def test_foreign_stale_and_release_context_refused(self):
        for key,value in (("GITHUB_RUN_ATTEMPT","2"),("GITHUB_JOB","prepared-n2"),
                          ("GITHUB_EVENT_NAME","push"),("GITHUB_REPOSITORY_ID","2"),
                          ("BW_BUILD_CLAIM","fixture")):
            with self.assertRaises(ValueError):
                build.context({**self.env,key:value},SOURCE)
        self.assertFalse(self.destination.exists())

    def test_failed_producer_and_expired_artifact_refused(self):
        self.job["conclusion"]="failure"
        with self.assertRaises(ValueError):
            self.acquire()
        self.job["conclusion"]="success"
        self.meta["expired"]=True
        with self.assertRaises(ValueError):
            self.acquire()
        self.api.archive.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_tamper_wrong_source_toolchain_and_digest(self):
        for field,value in (("source","d"*40),("toolchain","f"*64),("attempt",2)):
            old=self.manifest[field]
            self.manifest[field]=value
            self.seal()
            with self.assertRaisesRegex(ValueError,"manifest mismatch"):
                self.acquire()
            self.manifest[field]=old
        self.seal()
        self.archive=b"tamper"
        with self.assertRaisesRegex(ValueError,"archive digest/size"):
            self.acquire()
        self.assertFalse(self.destination.exists())

    def test_identical_a_b_and_wrong_architecture(self):
        self.contents["candidate-b"]=self.contents["candidate-a"]
        self.manifest["files"]["candidate-b"]=self.manifest["files"]["candidate-a"]
        self.seal()
        with self.assertRaisesRegex(ValueError,"variants identical"):
            self.acquire()
        path=self.root/"wrong"
        path.write_bytes(b"not an ELF")
        with self.assertRaisesRegex(ValueError,"Linux amd64 ELF"):
            build.validate(path,"n2-a",SOURCE,self.root)

    def test_opt_in_does_not_weaken_original_gates(self):
        wf=(ROOT/".github/workflows"/dag.N2).read_text()
        caller=(ROOT/".github/workflows"/dag.DAG).read_text()
        self.assertIn("vars.BOXWEAVE_PR_NATIVE_SHARED_BUILD == '1'",wf)
        self.assertIn("vars.BOXWEAVE_PR_NATIVE_SHARED_BUILD == '1'",caller)
        self.assertEqual(wf.count("continue-on-error:"),1)
        self.assertIn("steps.shared_build.outcome == 'success'",wf)
        n2=(ROOT/"scripts/n2_installed_lifecycle.sh").read_text()
        self.assertLess(n2.index("verify-env"), n2.index("sudo -n true"))
        self.assertLess(n2.index("scripts/release_native_input.py --directory"),n2.index("BW_PR_NATIVE_BUILD"))
        for marker in ("P1B_SCOPED_NOQUOTA_INSTALLED_ROOT_AND_RESTRICTED_WARNING",
                       "P1B_SCOPED_NOQUOTA_INSTALLED_LIFECYCLE_NATIVE_ABSENCE"):
            self.assertIn(marker,n2)
        self.assertIn("candidate-b",n2)
        self.assertIn("N2_N3_BUILD_SOURCE=VERIFIED_SAME_RUN",n2)
        self.assertIn("for attempt in 1 2 3",n2)
        self.assertIn("sudo unshare --net",n2)
        self.assertIn("scoped upgrade unexpectedly accepted",n2)
        self.assertIn("scoped wrapper upgrade unexpectedly accepted",n2)


if __name__ == "__main__":
    unittest.main()
