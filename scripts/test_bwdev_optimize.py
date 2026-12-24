"""Explicit maintenance navigation and bounded review, not owner authentication."""
import argparse
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context, scope, evolution
from harness.common import HarnessError

SKILL = ".agents/skills/boxweave-bdh-optimization/SKILL.md"


class OptimizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.write(SKILL, "baseline\n")
        self.write("AGENTS.md", "protected\n")
        self.write("dev/harness/learning.py", "retained\n")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       text=True).strip()

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def test_exact_lookup_is_navigation_only(self):
        for query, expected in (("BDH优化", True), ("BDH optimization", True),
                                ("不要BDH优化", False), ("Please explain BDH optimization", False),
                                ('quoted "BDH optimization"', False), ("CI failure", False),
                                ("BDH优化，只针对BOB是什么意思？", False),
                                ("BDH优化，不要执行", False), ("BDH优化，只调查不修改，之后合并", False),
                                ("BDH optimization, BOB only, for another repository", False),
                                ("BDH optimization, read-only?", False),
                                ("DuoDiscover", False),
                                ("calendar", False)):
            with self.subTest(query=query):
                result, code = context.run(argparse.Namespace(query=query, path=[], all=False,
                                                               limit=3, compact=True), ROOT)
                self.assertEqual(code, 0)
                self.assertEqual(any(a["id"] == "skill.bdh-optimize" for a in result["assets"]), expected)
                self.assertIn("not authorization", result["note"])

    def test_scoped_lookup_preserves_constraints_without_unrelated_routes(self):
        for query, hint in (
                ("BDH优化，只针对BOB", {"focus": "只针对bob"}),
                ("BDH优化，重点降低Token消耗", {"focus": "重点降低token消耗"}),
                ("BDH优化，重点降低 Token 消耗。", {"focus": "重点降低 token 消耗"}),
                ("BDH优化，只调查不修改", {"constraint": "READ_ONLY"}),
                ("BDH 优化：只优化 Skills，只调查，不修改", {"focus": "只优化 skills", "constraint": "READ_ONLY"}),
                ("BDH optimization, BOB only, read-only", {"focus": "bob only", "constraint": "READ_ONLY"}),
                ("BDH optimization: investigate only", {"constraint": "READ_ONLY"})):
            with self.subTest(query=query):
                result, code = context.run(argparse.Namespace(query=query, path=[], all=False,
                                                               limit=5, compact=True), ROOT)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"], [
                    {"id": "skill.bdh-optimize", "paths": [SKILL], "status": "Explicit"}])
                self.assertEqual(result["optimization_hint"], hint)
                self.assertIn("not authorization", result["note"])

    def test_optimizer_is_discoverable_but_explicit_in_both_entries(self):
        for path in (SKILL, SKILL.replace(".agents/", ".claude/")):
            name, description = context.skill_header(ROOT / path)
            self.assertEqual(name, "boxweave-bdh-optimization")
            self.assertIn("BDH优化", description)
            self.assertIn("explicit", description.lower())
            self.assertNotIn("disable-model-invocation: true", (ROOT / path).read_text())

    def test_development_helpers_still_need_individual_declarations(self):
        paths = ["scripts/bob_lab_receipt.py", "scripts/bob_lab_build.sh",
                 "scripts/test_bob_unknown_evidence.py", "scripts/mcp_catalog_diff.py",
                 "scripts/test_mcp_catalog_diff.py", "scripts/ci_run_report.py",
                 "scripts/ci_read_metrics.py", "scripts/dev_summary.sh", "scripts/test_dev_summary.py",
                 "docs/development/LAB_TOOLS.md", "docs/development/CI_DEVELOPER_TOOLS.md"]
        for path in paths:
            self.write(path, "fixture\n")
        result, failed = scope.review(self.root, self.base, paths)
        self.assertFalse(failed)
        self.assertEqual(result["changed_paths"], sorted(paths))
        result, failed = scope.review(self.root, self.base, paths[1:])
        self.assertTrue(failed)
        self.assertEqual(result["findings"], [{"path": paths[0], "reason": "OUTSIDE_DECLARED_SCOPE"}])

    def test_current_scope_allows_canonical_and_protects_retired_assets(self):
        self.assertTrue(scope.allowed_path(SKILL))
        self.assertTrue(scope.allowed_path(".agents/skills/boxweave-bdh-optimization/references/optimization.md"))
        self.assertTrue(scope.allowed_path("dev/harness/signals.py"))
        for path in (*scope.RETAINED_IMPLEMENTATIONS, "AGENTS.md", "dev/BOOTSTRAP.md",
                     "dev/legacy/p1/cli.py", "dev/learning/BDH-L012/00000001.json",
                     ".github/workflows/quality-gate.yml", "internal/install/stage.go",
                     "scripts/ci_change_scope.py", "scripts/pr191_s2_ci_gate.py",
                     "scripts/install_core.py", "scripts/release_plan.py", "scripts/other.py",
                     "scripts/bob_*.py", "scripts/bob_lab/fixture.py", "scripts/dev_../release.py",
                     "docs/development/AGENT_WORKFLOW.md", "docs/history/scripts/bob_lab.py",
                     ".agents/skills/boxweave-bdh-optimization/references/AGENTS.md"):
            with self.subTest(path=path):
                self.assertFalse(scope.allowed_path(path))
                with self.assertRaises(HarnessError):
                    scope.review(self.root, self.base, [path])

    def test_old_proposal_schema_is_not_new_scope_authority(self):
        self.assertEqual(evolution.proposal_path("dev/BOOTSTRAP.md"), "dev/BOOTSTRAP.md")
        self.assertFalse(scope.allowed_path("dev/BOOTSTRAP.md"))
        with self.assertRaises(HarnessError):
            evolution.proposal_path(SKILL)
        self.assertTrue(scope.allowed_path(SKILL))

    def test_no_change_and_dirty_candidate_distinct(self):
        result, failed = scope.review(self.root, self.base, [SKILL],
                                      expect_head=self.base, require_clean=True)
        self.assertFalse(failed)
        self.assertEqual(result["change_disposition"], "NO_VISIBLE_CHANGES")
        self.assertEqual(result["worktree"], "clean")
        self.write(SKILL, "corrected\n")
        result, failed = scope.review(self.root, self.base, [SKILL])
        self.assertFalse(failed)
        self.assertEqual(result["worktree"], "dirty")
        self.assertEqual(result["change_disposition"], "CHANGES_OBSERVED")
        with self.assertRaisesRegex(HarnessError, "clean"):
            scope.review(self.root, self.base, [SKILL], require_clean=True)
        self.assertEqual((self.root / SKILL).read_text(), "corrected\n")

    def test_exact_reviewed_commit_and_stale_head(self):
        self.write(SKILL, "corrected\n")
        self.git("add", SKILL)
        self.git("commit", "-qm", "bounded change")
        candidate = self.git("rev-parse", "HEAD")
        result, failed = scope.review(self.root, self.base, [SKILL], expect_head=candidate,
                                      require_clean=True)
        self.assertFalse(failed)
        self.assertEqual(result["changed_paths"], [SKILL])
        self.assertEqual(result["declared_paths"], [SKILL])
        with self.assertRaisesRegex(HarnessError, "head differs"):
            scope.review(self.root, self.base, [SKILL], expect_head=self.base)
        with self.assertRaisesRegex(HarnessError, "exact expected"):
            scope.review(self.root, self.base, [SKILL], expect_head="HEAD")

    def test_reverted_retired_change_not_hidden_by_clean_final_tree(self):
        name = "dev/harness/learning.py"
        self.write(name, "changed\n")
        self.git("add", name)
        self.git("commit", "-qm", "retired edit")
        self.write(name, "retained\n")
        self.git("add", name)
        self.git("commit", "-qm", "revert retired edit")
        result, failed = scope.review(self.root, self.base, [SKILL], require_clean=True)
        self.assertTrue(failed)
        self.assertEqual(result["change_disposition"], "CHANGES_OBSERVED")
        self.assertEqual(result["findings"], [{"path": name, "reason": "OUTSIDE_DECLARED_SCOPE"}])

    def test_scope_cli_remains_read_only_and_no_legacy_imports(self):
        source = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        probe = ("import sys; from pathlib import Path; from harness import cli; "
                 "cli.ROOT=Path(sys.argv[1]); "
                 "assert cli.main(['--json','scope','--base',sys.argv[2],'--allow',sys.argv[3],"
                 "'--expect-head',sys.argv[2],'--require-clean']) == 0; "
                 "print('MODULES='+','.join(sorted(sys.modules)))")
        before = self.git("status", "--porcelain")
        p = subprocess.run([sys.executable, "-c", probe, str(self.root), self.base, SKILL],
                           cwd=ROOT / "dev", capture_output=True, text=True, check=True)
        output, modules = p.stdout.split("MODULES=", 1)
        self.assertEqual(json.loads(output)["change_disposition"], "NO_VISIBLE_CHANGES")
        for name in ("learning", "episodes", "evolution", "feedback", "work", "workflow", "signals"):
            self.assertNotIn("harness." + name, modules.strip().split(","))
        self.assertEqual(before, self.git("status", "--porcelain"))
        self.assertEqual(source, subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                                        text=True).strip())


if __name__ == "__main__":
    unittest.main()
