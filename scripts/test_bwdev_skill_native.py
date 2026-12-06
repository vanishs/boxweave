"""Skill-native entry and lightweight command regression tests."""
import argparse
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context


class SkillNativeTests(unittest.TestCase):
    def test_verification_has_one_active_path_and_old_identity(self):
        rows = context.assets(ROOT)
        row = next(item for item in rows if item["id"] == "skill.verification")
        self.assertEqual(row["canonical_path"], ".agents/skills/verification/SKILL.md")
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


if __name__ == "__main__":
    unittest.main()
