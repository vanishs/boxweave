"""Native input planning and original immutable artifact fixtures, no host effects."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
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
BASE = "b"*40
RUN = 42
PR = 224
ROOT = Path(__file__).resolve().parents[1]


class LanePlan(unittest.TestCase):
    def test_all_modes_and_exact_workflow_flag_parity(self):
        data = lanes.manifest()
        release, pr = lanes.modes("release"), lanes.modes("pr")
        self.assertEqual((len(release), len(pr)), (29, 33))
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
            elif key == "PR287_UNKNOWN_LAB":
                self.assertNotIn(key+":", prepared)
                self.assertNotIn("scoped-unknown-lab", prepared)
            else:
                self.assertIn("      "+key+": "+chr(36)+"{{ "+expr+" }}", prepared)
        self.assertEqual(json.loads(re.search(r"mode: .*?\|\| '(\[.*?\])'", n2)[1]), release)
        for mode in pr:
            row = lanes.describe(mode, "pr")
            self.assertEqual(lanes.verify_env(dict(row["env"], GITHUB_EVENT_NAME="pull_request")), row)
            self.assertEqual(row["candidate_b"], "n2-b" if mode == "scoped-retirement" else None)
            if mode in release:
                row = lanes.describe(mode, "release")
                self.assertEqual(lanes.verify_env(dict(row["env"], GITHUB_EVENT_NAME="push")), row)
                self.assertEqual(row["candidate_a"], "original-sealed-release")
                self.assertEqual(row["candidate_b"], "n2-b")

    def test_unknown_conflicting_and_pr_only_release_rejected(self):
        for lane in ("unknown", "scoped-pr211-local", "scoped-unknown-lab"):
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
        self.expected = {"source": SOURCE, "tree": "b"*40, "toolchain": "c"*64,
                         "components": {k:"d"*64 for k in build.COMPONENTS}}
        repo = {"id": REPO_ID, "full_name": dag.REPO}
        self.run = {"id": RUN, "workflow_id": 123, "run_attempt": 1, "head_sha": SOURCE,
                    "event": "pull_request", "path": ".github/workflows/"+dag.DAG, "status": "in_progress", "conclusion": None,
                    "repository": repo, "head_repository": repo,
                    "pull_requests": [{"number": PR, "head": {"sha": SOURCE, "repo": repo},
                                       "base": {"ref": "v1", "sha": BASE, "repo": repo}}]}
        now = datetime.now(timezone.utc)
        self.job = {"id": 43, "run_id": RUN, "run_attempt": 1, "head_sha": SOURCE,
                    "name": build.BUILD_JOB, "status": "completed", "conclusion": "success",
                    "started_at": (now-timedelta(minutes=2)).isoformat(),
                    "completed_at": (now-timedelta(seconds=10)).isoformat(),
                    "steps": [{"name": s, "status": "completed", "conclusion": "success"}
                              for s in (build.BUILD_STEP, build.UPLOAD_STEP)]}
        self.consumer = {"id": 45, "run_id": RUN, "run_attempt": 1, "head_sha": SOURCE,
                         "name": build.current_lane_name("scoped-noquota"),
                         "status": "in_progress", "conclusion": None,
                         "started_at": (now-timedelta(seconds=5)).isoformat()}
        self.meta = {"id": 44, "name": "pr-native-build-attempt-1", "expired": False,
                     "expires_at": (now+timedelta(days=1)).isoformat(),
                     "created_at": (now-timedelta(minutes=1)).isoformat(),
                     "workflow_run": {"id": RUN, "head_sha": SOURCE, "repository_id": REPO_ID,
                                      "head_repository_id": REPO_ID}}
        self.contents = {"install-tests": b"guard-tests"}
        self.manifest = {"format": build.FORMAT, "recipe": build.RECIPE, **deepcopy(self.expected), "run_id": RUN, "pr": PR, "attempt": 1,
                         "files": {k: {"size":len(v), "sha256":hashlib.sha256(v).hexdigest()}
                                   for k,v in self.contents.items()}}
        self.source_key = {k:self.expected[k] for k in ("source","tree")}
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
                    "GITHUB_JOB":"installed-lifecycle", "N2_EVIDENCE_LANE":"scoped-noquota"}
        self.env["NATIVE_BUILD_HINT"] = json.dumps(build.hint_record(self.expected, RUN, PR, BASE))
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
            return {"jobs":[deepcopy(self.job),deepcopy(self.consumer)],"total_count":2}
        if path == prefix+"/artifacts?per_page=100":
            return {"artifacts":[deepcopy(self.meta)],"total_count":1}
        if path == "actions/artifacts/44":
            return deepcopy(self.meta)
        raise AssertionError(path)

    def acquire(self, consumer=None):
        # Transport, manifest, digest and context are real; fake bytes never execute.
        with patch.object(build,"source_identity",return_value=self.source_key), \
                patch.object(build,"fingerprint",return_value=consumer or self.expected), \
                patch.object(build,"validate") as validate, patch.object(build,"environment_detail_diagnostics"):
            build.acquire(self.api,SOURCE,self.destination,self.env)
            return validate

    def test_negative_hint_skips_all_api_and_transfers(self):
        original = self.env["NATIVE_BUILD_HINT"]
        variants = [("", "PREFILTER_UNAVAILABLE"), ("not-json", "PREFILTER_INVALID"),
                    ("x"*4097, "PREFILTER_INVALID"), ("{}", "PREFILTER_INVALID")]
        for field, value, reason in (
                ("run_id", RUN+1, "PREFILTER_IDENTITY"), ("pr", PR+1, "PREFILTER_IDENTITY"),
                ("attempt", 2, "PREFILTER_IDENTITY"), ("base", "e"*40, "PREFILTER_IDENTITY"),
                ("source", "e"*40, "PREFILTER_IDENTITY"), ("tree", "e"*40, "PREFILTER_IDENTITY"),
                ("format", True, "PREFILTER_INVALID"), ("format", 1, "PREFILTER_IDENTITY"),
                ("recipe", "other", "PREFILTER_IDENTITY"), ("toolchain", "raw", "PREFILTER_INVALID"),
                ("components", {"system": "raw environment"}, "PREFILTER_INVALID")):
            hint = json.loads(original)
            hint[field] = value
            variants.append((json.dumps(hint), reason))
        for raw, reason in variants:
            with self.subTest(reason=reason):
                self.env["NATIVE_BUILD_HINT"] = raw
                with self.assertRaisesRegex(ValueError, reason):
                    self.acquire()
                self.api.get.assert_not_called()
                self.api.archive.assert_not_called()
                self.assertFalse(self.destination.exists())

    def test_matching_hint_does_not_authorize_wrong_archive(self):
        self.manifest["components"]["packages"] = "e"*64
        self.manifest["toolchain"] = "f"*64
        self.seal()
        with self.assertRaisesRegex(ValueError, "MANIFEST_MISMATCH"):
            self.acquire()
        self.api.archive.assert_called_once()
        self.assertFalse(self.destination.exists())

    def test_package_diagnostics_are_advisory_and_partitioned(self):
        rows = b"gcc-13\t1\nlibc6:amd64\t2\nlinux-image-azure\t3\nnftables\t4\nother\t5\n"
        before = build.package_details(rows)
        for old, new, key in ((b"gcc-13\t1",b"gcc-13\t9","compiler"),
                              (b"libc6:amd64\t2",b"libc6:amd64\t9","libc"),
                              (b"linux-image-azure\t3",b"linux-image-azure\t9","kernel"),
                              (b"nftables\t4",b"nftables\t9","native"),
                              (b"other\t5",b"other\t9","other")):
            after = build.package_details(rows.replace(old,new))
            self.assertEqual([k for k in before if before[k] != after[k]], ["packages_"+key])
        self.assertEqual(before, build.package_details(b"\n".join(reversed(rows.splitlines()))))

    def test_optional_producer_failure_has_no_hint_and_original_lanes_continue(self):
        caller = (ROOT/".github/workflows"/dag.DAG).read_text()
        self.assertIn("steps.build.outcome == 'success' && steps.retain.outcome == 'success'", caller)
        self.assertIn("id: retain", caller)
        self.assertEqual(caller.count("native-build-hint: "), 2)
        self.assertEqual(caller.count("needs: [release-version-scope, native-build]"), 2)
        self.assertEqual(caller.count("!(needs.release-version-scope.result == 'success' && needs.release-version-scope.outputs.defer == 'true')"), 5)
        self.assertIn("python3 scripts/ci_change_scope.py --native", caller)
        # Setup, checkout, timeout, or either optional step failure all mean
        # absent output; it must not cause API calls or accept an artifact.
        self.env["NATIVE_BUILD_HINT"] = ""
        with self.assertRaisesRegex(ValueError, "PREFILTER_UNAVAILABLE"):
            self.acquire()
        self.api.get.assert_not_called()
        self.api.archive.assert_not_called()

    def test_different_consumer_environment_reuses_original_bytes(self):
        changed = deepcopy(self.expected)
        changed["toolchain"] = "f"*64
        changed["components"] = {key:"e"*64 for key in build.COMPONENTS}
        self.acquire(consumer=changed)
        self.assertEqual((self.destination/"install-tests").read_bytes(), self.contents["install-tests"])
        self.api.archive.assert_called_once()
        # After apt, no fingerprint equality gate; verified bytes and runtime are rechecked.
        with patch.object(build,"source_identity",return_value=self.source_key), \
                patch.object(build,"fingerprint",side_effect=AssertionError("no recheck environment equality")), \
                patch.object(build,"validate") as validate:
            build.verify_acquisition(self.destination,SOURCE,self.env,self.root)
            validate.assert_called_once()
            (self.destination/"install-tests").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError,"MANIFEST_MISMATCH"):
                build.verify_acquisition(self.destination,SOURCE,self.env,self.root)

    def test_unavailable_consumer_diagnostics_not_a_gate(self):
        with patch.object(build,"source_identity",return_value=self.source_key), \
                patch.object(build,"fingerprint",side_effect=ValueError("diagnostics unavailable")), \
                patch.object(build,"validate"), patch.object(build,"environment_detail_diagnostics"):
            build.acquire(self.api,SOURCE,self.destination,self.env)
        self.assertTrue(self.destination.exists())

    def test_consumer_source_drift_after_verified_archive_refused(self):
        changed = {**self.source_key,"tree":"e"*40}
        with patch.object(build,"source_identity",side_effect=[self.source_key,changed]), \
                patch.object(build,"consumer_diagnostics"), patch.object(build,"validate"):
            with self.assertRaisesRegex(ValueError,"CONSUMER_INPUT_DRIFT"):
                build.acquire(self.api,SOURCE,self.destination,self.env)
        self.api.archive.assert_called_once()
        self.assertFalse(self.destination.exists())

    def test_runtime_incompatible_falls_back_before_publication(self):
        with patch.object(build,"source_identity",return_value=self.source_key), \
                patch.object(build,"consumer_diagnostics"), \
                patch.object(build,"validate",side_effect=build.SharedUnavailable("RUNTIME_ABI")):
            with self.assertRaisesRegex(ValueError,"RUNTIME_ABI"):
                build.acquire(self.api,SOURCE,self.destination,self.env)
        self.api.archive.assert_called_once()
        self.assertFalse(self.destination.exists())

    def test_receipt_manifest_and_lane_recheck(self):
        self.acquire()
        with patch.object(build,"source_identity",return_value=self.source_key), patch.object(build,"validate"):
            with self.assertRaises(ValueError):
                build.verify_acquisition(self.destination,SOURCE,{**self.env,"N2_EVIDENCE_LANE":"scoped"},self.root)
            # The stored manifest digest is independently checked before the binary runs.
            manifest = self.destination/build.MANIFEST
            manifest.write_text(manifest.read_text()+" ")
            with self.assertRaisesRegex(ValueError,"MANIFEST_MISMATCH"):
                build.verify_acquisition(self.destination,SOURCE,self.env,self.root)

    def test_recovery_reuses_only_verified_scoped_original_and_both_entries(self):
        self.env["N2_EVIDENCE_LANE"] = "scoped"
        self.consumer["name"] = build.current_lane_name("scoped")
        self.acquire()
        listing = "\n".join(build.RECOVERY_TESTS) + "\n"
        with patch.object(build, "source_identity", return_value=self.source_key), \
                patch.object(build, "validate") as validate, \
                patch.object(build.subprocess, "check_output", return_value=listing) as command:
            build.verify_recovery_acquisition(self.destination, SOURCE, self.env, self.root)
            validate.assert_called_once()
            self.assertEqual(command.call_args.args[0][0], str((self.destination / "install-tests").resolve()))
            self.assertEqual(command.call_args.args[0][1], "-test.list")
            self.assertEqual(command.call_args.kwargs["env"]["LD_BIND_NOW"], "1")
        # No second authenticated archive acquisition, even for a late recheck.
        self.api.archive.assert_called_once()
        for bad in ("", build.RECOVERY_TESTS[0] + "\n", listing + build.RECOVERY_TESTS[0] + "\n"):
            with self.subTest(listing=bad), \
                    patch.object(build, "source_identity", return_value=self.source_key), \
                    patch.object(build, "validate"), \
                    patch.object(build.subprocess, "check_output", return_value=bad):
                with self.assertRaisesRegex(ValueError, "entrypoint missing"):
                    build.verify_recovery_acquisition(self.destination, SOURCE, self.env, self.root)
        for key, value in (("N2_EVIDENCE_LANE", "scoped-retirement"), ("N2_DEVELOPMENT", "1"),
                           ("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_EVENT_NAME", "push"),
                           ("BW_BUILD_CLAIM", "present"), ("GITHUB_JOB", "prepared-n2")):
            with self.subTest(field=key), patch.object(build.subprocess, "check_output") as execute:
                with self.assertRaises(ValueError):
                    build.verify_recovery_acquisition(self.destination, SOURCE, {**self.env, key: value}, self.root)
                execute.assert_not_called()
        (self.destination / "install-tests").write_bytes(b"tampered")
        with patch.object(build, "source_identity", return_value=self.source_key), \
                patch.object(build.subprocess, "check_output") as execute:
            with self.assertRaisesRegex(ValueError, "MANIFEST_MISMATCH"):
                build.verify_recovery_acquisition(self.destination, SOURCE, self.env, self.root)
            execute.assert_not_called()

    def test_recovery_recipe_and_failure_boundary_unchanged(self):
        script = (ROOT / "scripts/n2_installed_lifecycle.sh").read_text()
        block = script.split("# The optional same-run install-tests artifact", 1)[1].split(
            "# Deliberate incomplete native original", 1)[0]
        self.assertIn('test -z "$release_version"', block)
        self.assertIn('test "${N2_EVIDENCE_LANE:-}" = scoped', block)
        self.assertIn("scripts/ci_native_build.py verify-recovery", block)
        self.assertIn('cp "$BW_PR_NATIVE_BUILD/install-tests" "$work/n4-partial.test"', block)
        self.assertIn('CGO_ENABLED=1 go test -c -o "$work/n4-partial.test" ./internal/install', block)
        self.assertIn("chmod 0755", block)
        self.assertLess(block.index("\n  fi"), block.index("sudo python3 scripts/pr177_d4_installed_recovery.py"))
        self.assertNotIn("||", block.split("\n  fi", 1)[1])
        for name, filename in zip(build.RECOVERY_TESTS, (
                "scripts/pr177_d4_installed_recovery.py", "scripts/pr178_n4_partial.py")):
            self.assertIn("^" + name + "$", (ROOT / filename).read_text())

    def test_bundle_emits_exact_hint_only_after_stable_manifest(self):
        out = self.root/"github-output"
        env = {**self.env,"GITHUB_JOB":build.BUILD_JOB,"GITHUB_OUTPUT":str(out)}
        directory = self.root/"producer"
        def fake_build(profile, source, binary, temp):
            binary.write_bytes(b"fixture-only")
        with patch.object(build,"fingerprint",return_value=self.expected), \
                patch.object(build,"build",side_effect=fake_build), \
                patch.object(build,"environment_detail_diagnostics"):
            build.bundle(SOURCE,directory,env)
        self.assertEqual(json.loads(out.read_text().removeprefix("hint=")),
                         build.hint_record(self.expected,RUN,PR,BASE))
        record=json.loads((directory/build.MANIFEST).read_text())
        self.assertEqual(record["components"],self.expected["components"])
        changed=deepcopy(self.expected)
        changed["components"]["system"]="e"*64
        out.unlink()
        with patch.object(build,"fingerprint",side_effect=[self.expected,changed]), \
                patch.object(build,"build",side_effect=fake_build), \
                patch.object(build,"environment_detail_diagnostics"):
            with self.assertRaisesRegex(ValueError,"inputs changed"):
                build.bundle(SOURCE,self.root/"drift",env)
        self.assertFalse(out.exists())

    def test_original_bound_acquisition(self):
        v=self.acquire()
        self.assertEqual(v.call_count,1)
        self.assertEqual((self.destination/"install-tests").read_bytes(),b"guard-tests")
        self.assertFalse((self.destination/"candidate-a").exists())
        self.assertEqual(json.loads((self.destination/build.ACQUISITION).read_text())["artifact_id"],44)
        self.assertEqual(self.api.archive.call_args.args[0],44)

    def test_foreign_stale_and_release_context_refused(self):
        for key,value in (("GITHUB_RUN_ATTEMPT","2"),("GITHUB_JOB","prepared-n2"),
                          ("GITHUB_EVENT_NAME","push"),("GITHUB_REPOSITORY_ID","2"),
                          ("BW_BUILD_CLAIM","fixture"),("N2_EVIDENCE_LANE","unknown")):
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
            with self.assertRaisesRegex(ValueError,"MANIFEST_MISMATCH"):
                self.acquire()
            self.manifest[field]=old
        self.seal()
        self.archive=b"tamper"
        with self.assertRaisesRegex(ValueError,"archive digest/size"):
            self.acquire()
        self.assertFalse(self.destination.exists())

    def test_extra_member_and_wrong_architecture(self):
        self.contents["candidate-a"]=b"unexpected"
        self.seal()
        with self.assertRaisesRegex(ValueError,"archive inventory"):
            self.acquire()
        path=self.root/"wrong"
        path.write_bytes(b"not an ELF")
        with self.assertRaisesRegex(ValueError,"Linux amd64 ELF"):
            build.validate(path,"n2-a",SOURCE,self.root)

    def test_queued_aggregate_requires_independent_active_lane(self):
        self.run["status"]="queued"
        self.acquire()
        self.assertTrue(self.destination.exists())
        self.assertEqual(self.api.archive.call_count,1)

    def test_queued_without_active_lane_refused_with_bounded_retries(self):
        self.run["status"]="queued"
        self.consumer["status"]="queued"
        with patch.object(build.time,"sleep") as delay:
            with self.assertRaisesRegex(ValueError,"CONSUMER_VISIBILITY_PENDING"):
                self.acquire()
            self.assertEqual([c.args for c in delay.call_args_list],[(2,),(4,)])
        self.api.archive.assert_not_called()

    def test_transient_association_reobserved_not_bypassed(self):
        original=deepcopy(self.run)
        self.run["pull_requests"]=[]
        with patch.object(build.time,"sleep",side_effect=lambda _:self.run.update(original)) as delay:
            self.acquire()
        delay.assert_called_once_with(2)

    def test_wrong_identity_is_never_retried(self):
        original=deepcopy(self.run)
        for key,value in (("run_attempt",2),("head_sha","f"*40),("status","completed"),
                          ("event","push"),("path",".github/workflows/other.yml")):
            self.run=deepcopy(original)
            self.run[key]=value
            with patch.object(build.time,"sleep") as delay:
                with self.assertRaises(ValueError):
                    self.acquire()
                delay.assert_not_called()
        self.run=deepcopy(original)
        self.run["pull_requests"][0]["base"]["sha"]="e"*40
        with self.assertRaisesRegex(ValueError,"PR_ASSOCIATION"):
            self.acquire()
        self.api.archive.assert_not_called()

    def test_actual_consumer_identity_and_dependency_order(self):
        self.consumer["head_sha"]="f"*40
        with self.assertRaisesRegex(ValueError,"JOB_IDENTITY"):
            self.acquire()
        self.consumer["head_sha"]=SOURCE
        self.consumer["status"]="completed"
        with self.assertRaisesRegex(ValueError,"CONSUMER_NOT_ACTIVE"):
            self.acquire()
        self.consumer["status"]="in_progress"
        self.consumer["started_at"]=self.job["started_at"]
        with self.assertRaisesRegex(ValueError,"CONSUMER_NOT_ACTIVE"):
            self.acquire()
        self.api.archive.assert_not_called()

    def test_missing_or_failed_producer_step_and_nonblocking_fallback(self):
        self.job["steps"][1]["conclusion"]="failure"
        with self.assertRaisesRegex(ValueError,"PRODUCER_STEP_NOT_SUCCESS"):
            self.acquire()
        self.api.archive.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_producer_manifest_component_mismatch_is_not_accepted(self):
        self.manifest["components"]["system"]="e"*64
        self.manifest["toolchain"]="f"*64
        self.seal()
        with self.assertRaisesRegex(ValueError,"MANIFEST_MISMATCH"):
            self.acquire()
        self.assertFalse(self.destination.exists())

    def test_reobservation_detects_changed_original_consumer(self):
        def transfer(aid,path):
            path.write_bytes(self.archive)
            self.consumer["id"]=46
        self.api.archive.side_effect=transfer
        with self.assertRaisesRegex(ValueError,"ORIGINAL_BINDING_DRIFT"):
            self.acquire()
        self.assertFalse(self.destination.exists())

    def test_static_environment_digest_stays_identical(self):
        from ci_source_evidence import digest
        env={"RUNNER_ENVIRONMENT":"github-hosted","RUNNER_OS":"Linux","RUNNER_ARCH":"X64",
             "ImageOS":"ubuntu24","ImageVersion":"fixture"}
        details={"kernel":"k","machine":"x","uid":1000,"python":"p","go":{"version":"g"},
                 "tools":{"compiler":"hash"},"packages":"pkg","locale":["C"],"paths":["path"]}
        with patch.object(build.inputs,"tool_environment_details",return_value=details), \
                patch.object(build.inputs,"clean",return_value=True), \
                patch.object(build.inputs,"tree_inputs",return_value=("b"*40,"e"*40)):
            result=build.fingerprint(SOURCE,env)
            self.assertEqual(result["toolchain"],build.inputs.environment(ROOT,env))
            self.assertEqual(result["toolchain"],digest({"image":["ubuntu24","fixture"],"tools":digest(details)}))
            self.assertEqual(set(result["components"]),set(build.COMPONENTS))

    def test_runtime_abi_uses_real_loader_startup_not_package_equality(self):
        interp = "[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]"
        needed = "(NEEDED) Shared library: [libc.so.6]"
        listing = "TestPR178N3NativeDirectionGuard\n"
        path = self.root/"binary"
        with patch.object(build.platform,"system",return_value="Linux"), \
                patch.object(build.platform,"machine",return_value="x86_64"), \
                patch.object(build.Path,"is_file",return_value=True), \
                patch.dict(build.os.environ,{},clear=True), \
                patch.object(build.subprocess,"check_output",side_effect=[interp,needed,listing]) as command:
            build.runtime_abi(path)
            self.assertEqual(command.call_args.kwargs["env"]["LD_BIND_NOW"],"1")
        for program, dynamic, result in (
                ("wrong loader",needed,listing),
                (interp,needed+"\n(NEEDED) Shared library: [libother.so]",listing),
                (interp,needed+"\n(RUNPATH) /tmp",listing),
                (interp,needed,""),
                (interp,needed,subprocess.CalledProcessError(1,["fixture"]))):
            with patch.object(build.platform,"system",return_value="Linux"), \
                    patch.object(build.platform,"machine",return_value="x86_64"), \
                    patch.object(build.Path,"is_file",return_value=True), \
                    patch.dict(build.os.environ,{},clear=True), \
                    patch.object(build.subprocess,"check_output",side_effect=[program,dynamic,result]):
                with self.assertRaises((ValueError,subprocess.SubprocessError)):
                    build.runtime_abi(path)

    def test_opt_in_does_not_weaken_original_gates(self):
        wf=(ROOT/".github/workflows"/dag.N2).read_text()
        caller=(ROOT/".github/workflows"/dag.DAG).read_text()
        self.assertIn("vars.BOXWEAVE_PR_NATIVE_SHARED_BUILD == '1'",wf)
        self.assertIn("vars.BOXWEAVE_PR_NATIVE_SHARED_BUILD == '1'",caller)
        self.assertEqual(wf.count("continue-on-error:"),1)
        self.assertIn("    continue-on-error: true",caller)
        self.assertEqual(build.FILES,{"install-tests":"install-tests"})
        self.assertIn("steps.shared_build.outcome == 'success'",wf)
        n2=(ROOT/"scripts/n2_installed_lifecycle.sh").read_text()
        self.assertLess(n2.index("verify-env"), n2.index("sudo -n true"))
        self.assertLess(n2.index("scripts/release_native_input.py --directory"),n2.index("BW_PR_NATIVE_BUILD"))
        for marker in ("P1B_SCOPED_NOQUOTA_INSTALLED_ROOT_AND_RESTRICTED_WARNING",
                       "P1B_SCOPED_NOQUOTA_INSTALLED_LIFECYCLE_NATIVE_ABSENCE"):
            self.assertIn(marker,n2)
        self.assertIn("candidate-b",n2)
        self.assertIn("N2_N3_BUILD_SOURCE=VERIFIED_SAME_RUN",n2)
        self.assertLess(n2.index("ci_apt_stage ubuntu-packages"),n2.index("scripts/ci_native_build.py verify"))
        self.assertLess(n2.index("scripts/ci_native_build.py verify"),n2.index("for attempt in 1 2 3"))
        self.assertIn("for attempt in 1 2 3",n2)
        self.assertIn("sudo unshare --net",n2)
        self.assertIn("scoped upgrade unexpectedly accepted",n2)
        # Both former legacy and explicit fresh-only routes must refuse on
        # an installed controller; forward upgrades have a separate positive
        # witness in the retirement lane.
        for selector, message, refusal in (
            ("--guided-fresh-plan", "scoped legacy wrapper unexpectedly accepted",
             "legacy installation and upgrade unsupported"),
            ("--fresh", "scoped fresh-only wrapper unexpectedly accepted existing install",
             "existing installation; fresh-only request refused"),
        ):
            with self.subTest(selector=selector):
                start = n2.index("if sudo sh install.sh --plan " + selector,
                                 n2.index("scoped upgrade unexpectedly accepted"))
                end = n2.index("  grep -Fq", start)
                block = n2[start:n2.index("\n", end)]
                self.assertIn(message, block)
                self.assertIn("exit 1", block)
                self.assertIn(refusal, block)
        self.assertIn("INSTALL_SCOPED_WRAPPERS_REFUSE_LEGACY=PASS", n2)
        self.assertIn("scripts/pr203_forward_upgrade.py", n2)
        forward = (ROOT / "scripts/pr203_forward_upgrade.py").read_text()
        for marker in ("UNIFIED_INSTALL_UPGRADE_PLAN_NEGATIVE=PASS",
                       "UNIFIED_INSTALL_UPGRADE_ORIGINAL_RESUME=PASS",
                       "UNIFIED_INSTALL_UPGRADE_EXACT_NOOP=PASS"):
            self.assertIn(marker, forward)


if __name__ == "__main__":
    unittest.main()
