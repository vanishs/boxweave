"""Skill-native entry and lightweight command regression tests."""
import argparse
import json
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context, scope
from harness.common import HarnessError


class SkillNativeTests(unittest.TestCase):
    def test_verification_has_one_active_path_and_old_identity(self):
        rows = context.assets(ROOT)
        row = next(item for item in rows if item["id"] == "skill.verification")
        self.assertEqual(row["canonical_path"], ".agents/skills/boxweave-verification/SKILL.md")
        self.assertIn("dev/skills/verification/SKILL.md", row["paths"])
        out, code = context.run(argparse.Namespace(
            path=[], query="CI failure", limit=3, all=False), ROOT)
        self.assertEqual(code, 0)
        active = next(item for item in out["assets"] if item["id"] == row["id"])
        self.assertEqual(active["paths"], [row["canonical_path"]])
        self.assertEqual(sum(item["id"] == row["id"] for item in rows), 1)

    def test_context_does_not_import_learning_or_episode(self):
        probe = (
            "import sys; from harness import cli; "
            "assert cli.main(['--json','context','--query','CI failure','--limit','3']) == 0; "
            "print('MODULES=' + ','.join(sorted(sys.modules)))"
        )
        result = subprocess.run([sys.executable, "-c", probe], cwd=ROOT / "dev",
                                capture_output=True, text=True, check=True)
        modules = result.stdout.split("MODULES=")[-1].split(",")
        for name in ("learning", "episodes", "evolution", "feedback", "work", "workflow"):
            self.assertNotIn("harness." + name, modules)
        self.assertIn("harness.context", modules)

    def test_legacy_subcommand_help(self):
        result = subprocess.run([sys.executable, str(ROOT / "dev/bwdev"),
                                 "learn", "--help"], capture_output=True, text=True, check=True)
        self.assertIn("audit", result.stdout)

    def test_unrelated_query_stays_empty(self):
        out, code = context.run(argparse.Namespace(
            path=[], query="calendar", limit=3, all=False), ROOT)
        self.assertEqual(code, 0)
        self.assertEqual(out["assets"], [])

    def test_all_daily_skills_and_explicit_optimization(self):
        for name in ("boxweave-verification", "boxweave-dev-environment", "boxweave-task-resume",
                     "boxweave-bdh-optimization", "boxweave-duodiscover"):
            path = f".agents/skills/{name}/SKILL.md"
            row = next(item for item in context.assets(ROOT) if item["id"] == context.skill_asset_id(name))
            self.assertEqual(row["canonical_path"], path)
            self.assertTrue((ROOT / path).is_file())
            self.assertIn(path, (ROOT / f".claude/skills/{name}/SKILL.md").read_text())
        for query, expected in (("BDH优化", True), ("BDH optimization", True),
                                ('quoted "BDH optimization"', False),
                                ("BDH optimization mentioned during CI failure", False),
                                ("calendar", False)):
            with self.subTest(query=query):
                data, code = context.run(argparse.Namespace(
                    path=[], query=query, limit=3, all=False), ROOT)
                self.assertEqual(code, 0)
                self.assertEqual("skill.bdh-optimize" in [row["id"] for row in data["assets"]], expected)

    def test_abbreviated_global_option_keeps_legacy_behavior(self):
        result = subprocess.run([sys.executable, str(ROOT / "dev/bwdev"),
                                 "--j", "context", "--query", "CI failure"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["status"], "OBSERVED")

    def test_nested_subcommands_use_original_parser_contract(self):
        for args in (["verify", "plan"], ["work", "plan", "--kind", "guidance"],
                     ["learn", "audit", "dev/learning"]):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, str(ROOT / "dev/bwdev"),
                                         "--json", *args], cwd=ROOT,
                                        capture_output=True, text=True)
                self.assertIn(result.returncode, (0, 1), result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIn("status", json.loads(result.stdout))

    def test_scope_rejects_protected_and_outside_paths(self):
        for path in ("AGENTS.md", "dev/BOOTSTRAP.md", "internal/install/AGENTS.md",
                     ".agents/skills/boxweave-verification/references/AGENTS.md",
                     "docs/design/SECURITY.md", ".github/workflows/quality-gate.yml",
                     "dev/learning/BDH-L012/00000001.json", "dev/legacy/p1/cli.py",
                     ".agents/skills/boxweave-verification/../AGENTS.md"):
            with self.subTest(path=path):
                self.assertFalse(scope.allowed_path(path))
        self.assertTrue(scope.allowed_path(".agents/skills/boxweave-verification/SKILL.md"))

    def test_scope_includes_staged_unstaged_untracked_and_committed_revert(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], text=True).strip()
            git("init", "-q")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            skill = ".agents/skills/boxweave-verification/SKILL.md"
            (root / skill).parent.mkdir(parents=True)
            (root / skill).write_text("original")
            (root / "AGENTS.md").write_text("protected")
            git("add", ".")
            git("commit", "-qm", "baseline")
            base = git("rev-parse", "HEAD")
            (root / skill).write_text("edited")
            git("add", skill)
            (root / skill).write_text("original")
            data, failed = scope.review(root, base, [skill])
            self.assertFalse(failed, data)
            self.assertIn(skill, data["changed_paths"])
            (root / "extra").write_text("extra")
            self.assertTrue(scope.review(root, base, [skill])[1])
            (root / "extra").unlink()
            (root / "AGENTS.md").write_text("changed")
            git("add", "AGENTS.md")
            git("commit", "-qm", "changed protected")
            (root / "AGENTS.md").write_text("protected")
            git("add", "AGENTS.md")
            git("commit", "-qm", "reverted protected")
            data, failed = scope.review(root, base, [skill])
            self.assertTrue(failed)
            self.assertIn("AGENTS.md", [item["path"] for item in data["findings"]])
            with self.assertRaises(HarnessError):
                scope.review(root, base, ["AGENTS.md"])

    def test_scope_rejects_symlink_and_rename_to_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], text=True).strip()
            git("init", "-q")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            skill = ".agents/skills/boxweave-verification/SKILL.md"
            (root / skill).parent.mkdir(parents=True)
            (root / skill).write_text("original")
            git("add", ".")
            git("commit", "-qm", "baseline")
            base = git("rev-parse", "HEAD")
            (root / skill).unlink()
            (root / skill).symlink_to("../../../AGENTS.md")
            git("add", skill)
            self.assertTrue(scope.review(root, base, [skill])[1])
            (root / skill).unlink()
            (root / skill).write_text("original")
            git("add", skill)
            git("mv", skill, "AGENTS.md")
            data, failed = scope.review(root, base, [skill])
            self.assertTrue(failed)
            self.assertIn("AGENTS.md", [item["path"] for item in data["findings"]])


if __name__ == "__main__":
    unittest.main()
