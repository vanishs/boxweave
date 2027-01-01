"""Source-only consolidation fixtures, not hosted or native acceptance."""
from pathlib import Path
import os
import textwrap
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import ci_source_checks as checks
from ci_test_git import new_repo

ROOT = Path(__file__).resolve().parents[1]


class SourceChecks(unittest.TestCase):
    def setUp(self):
        self.root = new_repo(self)
        self.write("file", "base\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.write("file", "head\n")
        self.git("commit", "-qam", "head")
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def write(self, name, content):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def merge(self, different=False, wrong_parent=False):
        if different:
            self.write("other", "merge difference\n")
            self.git("add", "other")
        tree = self.git("write-tree")
        parents = ("-p", self.head, "-p", self.base) if wrong_parent else ("-p", self.base, "-p", self.head)
        merge = self.git("commit-tree", tree, *parents, "-m", "merge")
        self.git("checkout", "--detach", merge)
        return merge

    def align(self, event_sha, covered=True, head=None, event="pull_request"):
        return checks.align_s1(self.root, event_sha, head or self.head, event, covered)

    def test_exact_head_and_standalone(self):
        self.assertEqual(self.align(self.head), (True, "EXACT_HEAD"))
        self.assertEqual(self.align(self.head, covered=False), (False, "STANDALONE"))

    def test_identical_tree_aligned_to_actual_head(self):
        merge = self.merge()
        self.assertNotEqual(merge, self.head)
        self.assertEqual(self.align(merge), (True, "IDENTICAL_MERGE_TREE_ALIGNED_TO_EXACT_HEAD"))
        self.assertEqual(self.git("rev-parse", "HEAD"), self.head)

    def test_distinct_tree_retains_original(self):
        merge = self.merge(different=True)
        self.assertEqual(self.align(merge), (False, "DISTINCT_MERGE_TREE_OR_PARENT"))
        self.assertEqual(self.git("rev-parse", "HEAD"), merge)

    def test_wrong_parent_retains_original(self):
        merge = self.merge(wrong_parent=True)
        self.assertFalse(self.align(merge)[0])
        self.assertEqual(self.git("rev-parse", "HEAD"), merge)

    def test_missing_head_and_non_pr_fallback(self):
        merge = self.merge()
        self.assertFalse(self.align(merge, head="b"*40)[0])
        self.assertFalse(self.align(merge, event="push")[0])
        self.assertEqual(self.git("rev-parse", "HEAD"), merge)

    def test_dirty_checkout_wrong_identity_and_invalid_sha_fail(self):
        with self.assertRaisesRegex(ValueError, "checkout mismatch"):
            self.align(self.base)
        with self.assertRaisesRegex(ValueError, "40-character"):
            self.align("invalid")
        self.write("file", "dirty\n")
        with self.assertRaisesRegex(ValueError, "must be clean"):
            self.align(self.head)
        self.assertEqual((self.root / "file").read_text(), "dirty\n")

    def test_shell_guard_checks_tracked_files_and_propagates_failure(self):
        self.write("has spaces.sh", "echo okay\n")
        self.git("add", "has spaces.sh")
        checks.check_shell(self.root)
        self.write("has spaces.sh", "if then\n")
        with self.assertRaises(subprocess.CalledProcessError):
            checks.check_shell(self.root)
        with patch.object(checks.subprocess, "check_output", side_effect=subprocess.CalledProcessError(1, "git")):
            with self.assertRaises(subprocess.CalledProcessError):
                checks.check_shell(self.root)

    def test_distribution_markers(self):
        checks.distribution_markers(ROOT)
        self.write("scripts/s2_p1_bound_create_receipt_fault.sh",
                   "\n".join(f"grep -Fqx S4_A_{x}=PASS" for x in ("A", "B", "C")))
        self.write("scripts/s2_p1_bound_create_receipt_fault_probe.go", '"S4_A_A=PASS"')
        with self.assertRaisesRegex(ValueError, "marker mismatch"):
            checks.distribution_markers(self.root)

    def test_cgo_rejection_requires_exact_diagnostic(self):
        script = ROOT / "scripts/ci_s1_source.sh"
        fake = self.root / "go-fixture"
        for body, expected in (
            ("echo ERROR_BOXWEAVE_SQLITE_REQUIRES_CGO_ENABLED >&2; exit 1", 0),
            ("echo unrelated >&2; exit 1", 1),
            ("exit 0", 1),
        ):
            fake.write_text("#!/bin/sh\nif [ \"$1\" = env ]; then echo 1; exit 0; fi\n" + body + "\n")
            fake.chmod(0o755)
            result = subprocess.run(["bash", str(script), "cgo"], cwd=self.root,
                                    env={"GO": str(fake), "PATH": "/usr/bin:/bin"},
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(result.returncode, expected)


class PrivateGitFixture(unittest.TestCase):
    def test_independent_repositories_and_cleanup(self):
        owner = unittest.TestCase()
        try:
            one = new_repo(owner)
            two = new_repo(owner, name="Other fixture", email="other@example.invalid")
            self.assertNotEqual(one, two)
            for root, name in ((one, "Fixture"), (two, "Other fixture")):
                self.assertEqual(subprocess.check_output(
                    ["git", "config", "--local", "user.name"], cwd=root, text=True).strip(), name)
                self.assertEqual(subprocess.check_output(
                    ["git", "config", "--local", "commit.gpgsign"], cwd=root, text=True).strip(), "false")
                subprocess.run(["git", "commit", "--allow-empty", "-qm", "fixture"], cwd=root, check=True)
        finally:
            owner.doCleanups()
        self.assertFalse(one.exists())
        self.assertFalse(two.exists())


class WorkflowRetention(unittest.TestCase):
    def test_same_run_dependency_and_independent_fallbacks(self):
        quality, s1, distribution = ((ROOT / ".github/workflows" / x).read_text()
                                     for x in ("quality-gate.yml", "v1-s1-check.yml", "v1-release.yml"))
        self.assertIn("name: quality-gate", quality)
        self.assertIn("name: Complete offline Python regression (clean runner)", quality)
        for command in ("python3 scripts/check_format.py", "go run scripts/check_yaml.go",
                        "python3 scripts/ci_source_checks.py shell", "go vet ./...",
                        "make ci-python", "make ci-model", "make ci-module", "make ci-race", "make ci-build"):
            self.assertIn("run: " + command, quality)
        self.assertIn("EXACT_BEFORE: ${{ github.event.pull_request.base.sha || github.event.before }}", quality)
        for job, workflow in (("source-s1", "v1-s1-check.yml"), ("distribution", "v1-release.yml")):
            section = quality.split("\n  " + job + ":\n", 1)[1]
            section = section.split("\n\n", 1)[0]
            self.assertIn("needs: quality-gate" if job == "source-s1" else "needs: [quality-gate, distribution-build]", section)
            self.assertIn("uses: ./.github/workflows/" + workflow, section)
            self.assertIn("common-source-verified: ${{ needs.quality-gate.outputs.full == 'true' }}", section)
        self.assertNotIn("pull_request:", distribution.split("permissions:", 1)[0])
        self.assertIn('branches: ["release/v1.*-rc.*"]', distribution)
        self.assertIn("workflow_call:", s1)
        self.assertIn("workflow_dispatch:", s1)
        self.assertIn("workflow_call:", distribution)
        for workflow in (s1, distribution):
            self.assertIn("github.workflow_ref", workflow)
            self.assertIn("default: false", workflow)
        self.assertIn("run: make ci-s1-common", s1)
        for name in ("ci-s1-cgo", "ci-s1-smoke", "ci-s1-mcp"):
            self.assertIn("run: make " + name, s1)
        self.assertIn('if [[ "$QUALITY_COVERED" != true ]]; then', distribution)
        self.assertIn("make verify", distribution)
        self.assertIn("make ci-distribution-probes", distribution)
        self.assertIn("go test -count=1 ./...", distribution)
        self.assertIn("needs: [scope, source, linux]", distribution)

    def test_parallel_distribution_has_explicit_join_and_rc_retention(self):
        quality=(ROOT/".github/workflows/quality-gate.yml").read_text()
        dist=(ROOT/".github/workflows/v1-release.yml").read_text()
        build=quality.split("\n  distribution-build:\n",1)[1].split("\n\n",1)[0]
        join=quality.split("\n  distribution:\n",1)[1]
        self.assertNotIn("needs:",build)
        self.assertIn("actions: read",build)
        self.assertIn("phase: build",build)
        self.assertIn("needs: [quality-gate, distribution-build]",join)
        self.assertIn("phase: finalize",join)
        self.assertIn("needs.distribution-build.outputs.ready == 'true'",join)
        self.assertIn("needs.quality-gate.outputs.full",join)
        self.assertIn("default: full",dist)
        self.assertIn("inputs.phase != 'finalize' && needs.scope.outputs.build == 'true'",dist)
        self.assertIn("prebuilt-build: ${{ needs.distribution-build.outputs.build }}",join)
        self.assertIn("needs.scope.outputs.build == 'true' && ((inputs.phase",dist)
        self.assertIn("run: python3 scripts/ci_change_scope.py --distribution",dist)
        self.assertIn("inputs.phase != 'build' && needs.scope.outputs.full == 'true'",dist)
        self.assertIn("true:success|false:skipped",dist)
        self.assertIn('test "$PREBUILT_READY" = true',dist)
        self.assertIn('test "$PREBUILT_FULL" = "$CLASSIFIED_FULL"',dist)
        self.assertIn('test "$QUALITY_FULL" = "$CLASSIFIED_FULL"',dist)
        self.assertIn("needs.scope.result == 'success' && needs.source.result == 'success'",dist)
        self.assertIn("inputs.prebuilt-ready && needs.linux.result == 'skipped'",dist)
        self.assertIn("inputs.phase != 'finalize' && needs.linux.result == 'success'",dist)
        self.assertIn("cancel-in-progress: false",dist)
        self.assertIn("format('v1-candidate-{0}', github.ref)",dist)
        self.assertIn('test "$GITHUB_RUN_ATTEMPT" = 1',dist)
        self.assertIn("needs: [native-s25-gate, candidate]",dist)
        self.assertIn("make ci-distribution-probes",dist)
        self.assertIn("go test -count=1 ./...",dist)

    def test_parallel_distribution_verdict_and_join_fail_closed(self):
        dist=(ROOT/".github/workflows/v1-release.yml").read_text()

        def body(name):
            step=dist.split("      - name: "+name+"\n",1)[1]
            return textwrap.dedent(step.split("        run: |\n",1)[1].split("\n\n",1)[0].split("\n      - name:",1)[0])

        verdict=body("Require both actual architecture builds or verified lightweight scope")
        join=body("Require matching scope and successful early build")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"output"
            for scope in ("success","failure","cancelled","skipped"):
                for full in ("true","false",""):
                    for linux in ("success","failure","cancelled","skipped"):
                        with self.subTest(scope=scope,full=full,linux=linux):
                            out.write_text("")
                            env={**os.environ,"GITHUB_OUTPUT":str(out),"SCOPE_RESULT":scope,
                                 "FULL":full,"LINUX_RESULT":linux}
                            rc=subprocess.run(["bash","-c",verdict],env=env).returncode
                            good=scope=="success" and (full,linux) in (("true","success"),("false","skipped"))
                            self.assertEqual(rc==0,good)
                            self.assertEqual(out.read_text(),"ready=true\n" if good else "")
            for ready in ("true","false",""):
                for prebuilt in ("true","false",""):
                    for quality in ("true","false",""):
                        for actual in ("true","false",""):
                            with self.subTest(ready=ready,prebuilt=prebuilt,quality=quality,actual=actual):
                                env={**os.environ,"PREBUILT_READY":ready,"PREBUILT_FULL":prebuilt,
                                     "QUALITY_FULL":quality,"CLASSIFIED_FULL":actual,
                                     "PREBUILT_BUILD":actual}
                                rc=subprocess.run(["bash","-c",join],env=env).returncode
                                self.assertEqual(rc==0,ready=="true" and actual in ("true","false")
                                                 and prebuilt==quality==actual)
            select=body("Preserve original same-run candidate decision")
            for full,early,late,valid in (("true","false","true",True), ("true","true","false",True),
                                          ("false","true","false",False), ("true","","false",False),
                                          ("false","false","false",True)):
                out.write_text("")
                env={**os.environ,"GITHUB_OUTPUT":str(out),"PHASE":"finalize",
                     "CLASSIFIED_FULL":full,"CLASSIFIED_BUILD":late,"PREBUILT_BUILD":early}
                self.assertEqual(subprocess.run(["bash","-c",select],env=env).returncode==0,valid)
                if valid:
                    self.assertEqual(out.read_text(),"build="+early+"\n")

    def test_canonical_groups_retain_commands(self):
        makefile = (ROOT / "Makefile").read_text()
        runner = (ROOT / "scripts/ci_python_groups.py").read_text()
        self.assertIn('unittest.defaultTestLoader.discover("scripts", pattern="test_*.py")', runner)
        for command in ("$(PYTHON) scripts/ci_python_groups.py", "scripts/pr188_h3a_oauth.py", "TestN4ProjectCapacityAndNetworkAudit1024LocalBudget",
                        "N3NativeProject1024ObjectsAnd1025FailureNoPartial", "N3NativeSnapshotFullNetworkLeaseRaceIsFailClosed",
                        "test -tags=s1lab -count=1 ./internal/install", "test -race -count=1 ./...", "mod tidy -diff",
                        "TestHTTPAuthorizationHostOriginAndRevocation", "TestOfficialMCPHandshakeAndS2ReadTools",
                        "TestBH019DottedMCPFieldsAndAgentHelp"):
            self.assertIn(command, makefile)


if __name__ == "__main__":
    unittest.main()
