"""Observe ordinary navigation isolation without disabling explicit old routes."""
import argparse
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context

RETIRED = {"learning", "episodes", "evolution", "feedback", "work", "workflow", "signals"}


class RetentionTests(unittest.TestCase):
    def test_normal_discovery_does_not_read_old_skill_bodies(self):
        with patch.object(context, "skill_header", wraps=context.skill_header) as read:
            result, code = context.run(argparse.Namespace(query="CI failure", path=[], all=False,
                                                           limit=5, compact=True), ROOT)
        self.assertEqual(code, 0)
        self.assertTrue(result["assets"])
        paths = [call.args[0].relative_to(ROOT).as_posix() for call in read.call_args_list]
        expected = {p.relative_to(ROOT).as_posix()
                    for p in (ROOT / ".agents/skills").glob("*/SKILL.md")}
        self.assertTrue(expected)
        self.assertCountEqual(paths, expected)
        self.assertTrue(all(path.startswith(".agents/skills/") for path in paths))

    def test_explicit_candidates_not_normal_recommendations(self):
        excluded = {"tool.transfer-plan", "tool.staged-batch", "tool.go-failure-index",
                    "tool.feedback-signal", "skill.continuous-learning", "skill.harness-improver"}
        for query in ("transfer plan", "staged source export", "go failure index", "continuous learning",
                      "feedback", "CI failure", "源码传输"):
            with self.subTest(query=query):
                result, code = context.run(argparse.Namespace(query=query, path=[], all=False,
                                                               limit=50, compact=True), ROOT)
                self.assertEqual(code, 0)
                self.assertTrue(excluded.isdisjoint(a["id"] for a in result["assets"]))
        self.assertTrue(excluded.issubset(a["id"] for a in context.assets(ROOT)))

    def test_ordinary_commands_do_not_import_retired_or_feedback(self):
        probe = ("import json,sys; from harness import cli; "
                 "args=json.loads(sys.argv[1]); "
                 "exec('try:\\n code=cli.main(args)\\nexcept SystemExit as e:\\n code=e.code'); "
                 "print('MODULES='+','.join(sorted(sys.modules))); sys.exit(code)")
        for args in (["--help"], ["--json", "context", "--query", "CI failure"],
                     ["--json", "context", "--query", "BDH优化"], ["--json", "doctor"],
                     ["--json", "verify", "plan"], ["--json", "context", "--all"]):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, "-c", probe, json.dumps(args)],
                                        cwd=ROOT / "dev", capture_output=True, text=True, check=True)
                modules = set(result.stdout.split("MODULES=")[-1].strip().split(","))
                self.assertIn("harness.cli", modules)
                self.assertTrue({"harness."+x for x in RETIRED}.isdisjoint(modules))
                self.assertFalse(any(x.startswith(("legacy.", "harness.legacy.")) for x in modules))

    def test_current_entry_points_link_canonical_resume(self):
        docs = (ROOT / "docs/INDEX.md").read_text()
        template = (ROOT / "dev/templates/CHECKPOINT.md").read_text()
        self.assertIn("../.agents/skills/boxweave-task-resume/SKILL.md", docs)
        self.assertNotIn("../dev/skills/task-resume/SKILL.md", docs)
        self.assertIn("../../.agents/skills/boxweave-task-resume/references/continuity.md", template)
        self.assertNotIn("../skills/task-resume/SKILL.md", template)

    def test_legacy_help_remains_explicit(self):
        for args in (["dev/bwdev", "learn", "--help"], ["dev/bwdev", "work", "--help"],
                     ["dev/bwdev", "task", "--help"], ["dev/transfer_plan.py", "--help"]):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, *args], cwd=ROOT,
                                        capture_output=True, text=True, check=True)
                self.assertIn("usage:", result.stdout.lower())


if __name__ == "__main__":
    unittest.main()
