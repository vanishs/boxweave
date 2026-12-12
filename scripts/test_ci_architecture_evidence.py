"""Architecture proof calibration with real Git integration and mock Actions."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import ci_architecture_evidence as arch
import ci_source_evidence as source
import test_ci_source_evidence as fixture

NOW = fixture.NOW
ENV = fixture.ENV


class ArchitectureEvidence(unittest.TestCase):
    setUp = fixture.GitInputs.setUp
    git = fixture.GitInputs.git
    write = fixture.GitInputs.write
    commit = fixture.GitInputs.commit
    original = fixture.IntegratedReuse.original

    def integration(self, target, squash=False):
        self.write("fixture.go", "package fixture\n")
        pr = self.commit("pr")
        old = self.original(pr, self.base)
        old.run["workflow_id"] = 411809115
        tree = self.git("write-tree")
        parents = ["-p", self.base] if squash else ["-p", self.base, "-p", pr]
        merged = self.git("commit-tree", tree, *parents, "-m", "integration")
        self.git("checkout", "--detach", merged)
        expected = {"source": merged, "tree": tree, "arch": target, "environment": ENV}
        old.job["name"] = "distribution-build / v1-linux-" + target + "-cgobuild"
        old.job["steps"] = [{"name": n, "status": "completed", "conclusion": "success"}
                            for n in ("Verify exact architecture regression context",
                                      arch.TEST, arch.RECORD, arch.RETAIN)]
        old.meta["name"] = f"architecture-evidence-{target}-11-1"
        old.receipt = arch.receipt({**expected, "source": pr}, 11)
        self.seal(old)
        if squash:
            row = {**old.run["pull_requests"][0], "id": 888, "state": "closed",
                   "merged_at": "2026-12-11T09:33:09Z", "merge_commit_sha": merged}
            row["head"]["ref"] = "topic"
            old.data["commits/" + merged + "/pulls?per_page=100"] = [row]
        return old, expected

    def seal(self, old):
        with zipfile.ZipFile(old.archive, "w") as z:
            z.writestr("architecture.json", json.dumps(old.receipt))
        raw = old.archive.read_bytes()
        old.meta.update(digest="sha256:" + hashlib.sha256(raw).hexdigest(), size_in_bytes=len(raw))

    def test_actual_merge_and_squash_independent_architecture_proof(self):
        for target, squash in (("amd64", False), ("arm64", True)):
            with self.subTest(target=target, squash=squash):
                self.git("checkout", "--detach", self.base)
                old, expected = self.integration(target, squash=squash)
                if squash:
                    old.run["pull_requests"] = []
                result = arch.reuse(self.root, old.api, expected, self.base, NOW)
                self.assertEqual(result["source"], old.source)
                self.assertNotEqual(result["source"], expected["source"])
                self.assertEqual(result["artifact_id"], 13)

    def test_wrong_arch_environment_step_and_missing_producer_refused(self):
        old, expected = self.integration("amd64")
        for change in ({"arch": "arm64"}, {"environment": "f"*64}, {"tree": "f"*40}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                arch.reuse(self.root, old.api, {**expected, **change}, self.base, NOW)
        for row, key, val in ((old.run, "run_attempt", 2),
                              (old.run, "conclusion", "failure"),
                              (old.job["steps"][1], "conclusion", "skipped"),
                              (old.job, "head_sha", expected["source"]),
                              (old.meta, "expired", True)):
            with self.subTest(key=key):
                previous = row[key]
                row[key] = val
                with self.assertRaises(ValueError):
                    arch.reuse(self.root, old.api, expected, self.base, NOW)
                row[key] = previous
        old.data[old.query] = fixture.page("workflow_runs", [])
        with self.assertRaises(ValueError):
            arch.reuse(self.root, old.api, expected, self.base, NOW)

    def test_different_tree_and_changed_attempt_never_reuse(self):
        old, expected = self.integration("arm64", squash=True)
        path = "commits/" + expected["source"] + "/pulls?per_page=100"
        old.data[path][0]["merge_commit_sha"] = "f"*40
        with self.assertRaises(ValueError):
            arch.reuse(self.root, old.api, expected, self.base, NOW)
        old.data[path][0]["merge_commit_sha"] = expected["source"]
        def changed(aid, dest):
            dest.write_bytes(old.archive.read_bytes())
            old.run["run_attempt"] = 2
        old.api.archive.side_effect = changed
        with self.assertRaises(ValueError):
            arch.reuse(self.root, old.api, expected, self.base, NOW)

    def test_only_actual_pr_test_retains_receipt_and_optional_failure_executes(self):
        head = self.commit("original")
        expected = {"source": head, "tree": self.git("rev-parse", "HEAD^{tree}"),
                    "arch": "amd64", "environment": ENV}
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            directory = Path(tmp) / "proof"
            env = {"GITHUB_RUN_ID": "11", "GITHUB_OUTPUT": str(output),
                   "EXECUTED_ARCH_TEST": "success"}
            with patch.object(source, "hosted_context", return_value=("pull_request", {})), \
                    patch.object(arch, "inputs", return_value=expected):
                arch.prepare(self.root, head, "amd64", directory, env, None)
                self.assertIn("reused=false", output.read_text())
                for outcome in ("skipped", "failure"):
                    arch.record(self.root, head, "amd64", directory,
                                {**env, "EXECUTED_ARCH_TEST": outcome})
                    self.assertFalse((directory / "architecture.json").exists())
                arch.record(self.root, head, "amd64", directory, env)
                self.assertEqual(json.loads((directory / "architecture.json").read_text()),
                                 arch.receipt(expected, 11))
            with patch.object(source, "hosted_context", return_value=("push", {"before": self.base})), \
                    patch.object(arch, "inputs", return_value=expected), \
                    patch.object(arch, "reuse", side_effect=ValueError("unavailable")):
                fallback = Path(tmp) / "fallback"
                arch.prepare(self.root, head, "amd64", fallback, env, "fixture-token")
                arch.record(self.root, head, "amd64", fallback, env)
                self.assertFalse((fallback / "architecture.json").exists())
                self.assertTrue(output.read_text().endswith("ready=false\n"))

    def test_unreviewed_workflow_and_wrong_runner_refuse_before_tool_fingerprint(self):
        head = self.commit("fixture")
        env = {"RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Linux",
               "RUNNER_ARCH": "X64", "ImageOS": "ubuntu24", "ImageVersion": "fixture"}
        with patch.object(source, "clean", return_value=True), \
                patch.object(source, "reviewed_regression", return_value=True), \
                patch.object(source, "git", return_value=b"unreviewed"), \
                patch.object(source, "tool_environment_details") as tools:
            with self.assertRaisesRegex(ValueError, "unreviewed architecture checkout"):
                arch.inputs(self.root, head, "amd64", env)
            tools.assert_not_called()
            with patch.object(arch, "REVIEWED_DISTRIBUTION",
                              hashlib.sha256(b"unreviewed").hexdigest()):
                with self.assertRaisesRegex(ValueError, "unreviewed architecture execution"):
                    arch.inputs(self.root, head, "arm64", env)
                tools.assert_not_called()

    def test_hosted_image_identity_is_architecture_specific(self):
        head = self.commit("fixture")
        data = b"reviewed"
        with patch.object(source, "clean", return_value=True), \
                patch.object(source, "reviewed_regression", return_value=True), \
                patch.object(source, "git", return_value=data), \
                patch.object(arch, "REVIEWED_DISTRIBUTION", hashlib.sha256(data).hexdigest()), \
                patch.object(source, "tool_environment_details", return_value={"fixture": True}) as tools, \
                patch.object(source, "command", return_value=b"{}"), \
                patch.object(source, "tree_inputs", return_value=("a"*40, "b"*64)), \
                patch.object(arch.platform, "machine") as machine:
            for target, runner, host, image, wrong in (
                    ("amd64", "X64", "x86_64", "ubuntu24", "ubuntu24-arm64"),
                    ("arm64", "ARM64", "aarch64", "ubuntu24-arm64", "ubuntu24")):
                with self.subTest(target=target):
                    machine.return_value = host
                    env = {"RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Linux",
                           "RUNNER_ARCH": runner, "ImageOS": image, "ImageVersion": "20261207.207.1"}
                    good = arch.inputs(self.root, head, target, env)
                    self.assertEqual(good["arch"], target)
                    tools.assert_called_with(self.root, env, arch=target)
                    changed = arch.inputs(self.root, head, target, {**env, "ImageVersion": "20261208.1"})
                    self.assertNotEqual(good["environment"], changed["environment"])
                    for bad in (wrong, "ubuntu22", ""):
                        with self.assertRaisesRegex(source.InputUnavailable, "unreviewed architecture execution"):
                            arch.inputs(self.root, head, target, {**env, "ImageOS": bad})

    def test_unavailable_input_phase_is_sanitized_and_falls_back(self):
        import io
        from contextlib import redirect_stdout
        head=self.commit("original")
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)/"proof"
            output=Path(tmp)/"output"
            env={"GITHUB_RUN_ID":"11","GITHUB_OUTPUT":str(output),"EXECUTED_ARCH_TEST":"success"}
            capture=io.StringIO()
            with patch.object(source,"hosted_context",return_value=("pull_request",{})), \
                    patch.object(arch,"inputs",side_effect=source.InputUnavailable("TOOL_ENVIRONMENT","private path")), \
                    redirect_stdout(capture):
                arch.prepare(self.root,head,"arm64",directory,env,None)
                arch.record(self.root,head,"arm64",directory,env)
            self.assertIn("CI_ARCHITECTURE_FALLBACK=TOOL_ENVIRONMENT",capture.getvalue())
            self.assertIn("CI_ARCHITECTURE_RECORD_REFUSED=RECORD_INPUTS_MISSING",capture.getvalue())
            self.assertNotIn("private path",capture.getvalue())
            self.assertIn("reused=false",output.read_text())
            self.assertFalse((directory/"architecture.json").exists())

    def test_workflow_distinguishes_test_build_and_manifest(self):
        body = (arch.ROOT / arch.DISTRIBUTION).read_text()
        self.assertIn("if: steps.arch_plan.outcome != 'success' || steps.arch_plan.outputs.reused != 'true'", body)
        self.assertIn("if: steps.arch_test.outcome == 'success' && steps.arch_plan.outcome == 'success'", body)
        self.assertIn("run: go test -count=1 ./...", body)
        build = body.split("- name: Verify native target, source version, CGO and build exact candidate", 1)[1]
        build = build.split("- uses: actions/upload-artifact@v4", 1)[0]
        self.assertNotIn("go test", build)
        self.assertNotIn("arch_plan", build)
        self.assertIn("python3 scripts/ci_candidate_build.py", build)
        self.assertIn("name: v1-linux-", body)
        self.assertIn("name: v1-exact-source-two-arch-manifest", body)


if __name__ == "__main__":
    unittest.main()
