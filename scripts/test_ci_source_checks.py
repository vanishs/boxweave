"""Source-only consolidation fixtures, not hosted or native acceptance."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import ci_source_checks as checks

ROOT = Path(__file__).resolve().parents[1]


class SourceChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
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


class WorkflowRetention(unittest.TestCase):
    def test_same_run_dependency_and_independent_fallbacks(self):
        quality, s1, distribution = ((ROOT / ".github/workflows" / x).read_text()
                                     for x in ("quality-gate.yml", "v1-s1-check.yml", "v1-release.yml"))
        self.assertIn("name: quality-gate", quality)
        self.assertIn("name: Complete offline Python regression (clean runner)", quality)
        for name in ("ci-format", "ci-yaml", "ci-shell", "ci-python", "ci-model", "ci-module", "ci-vet", "ci-race", "ci-build"):
            self.assertIn("run: make " + name, quality)
        for job, workflow in (("source-s1", "v1-s1-check.yml"), ("distribution", "v1-release.yml")):
            section = quality.split("\n  " + job + ":\n", 1)[1]
            section = section.split("\n\n", 1)[0]
            self.assertIn("needs: quality-gate", section)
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

    def test_canonical_groups_retain_commands(self):
        makefile = (ROOT / "Makefile").read_text()
        for command in ("-p 'test_*.py'", "scripts/pr188_h3a_oauth.py", "TestN4ProjectCapacityAndNetworkAudit1024LocalBudget",
                        "N3NativeProject1024ObjectsAnd1025FailureNoPartial", "N3NativeSnapshotFullNetworkLeaseRaceIsFailClosed",
                        "test -tags=s1lab -count=1 ./internal/install", "test -race -count=1 ./...", "mod tidy -diff",
                        "TestHTTPAuthorizationHostOriginAndRevocation", "TestOfficialMCPHandshakeAndS2ReadTools",
                        "TestBH019DottedMCPFieldsAndAgentHelp"):
            self.assertIn(command, makefile)


if __name__ == "__main__":
    unittest.main()
